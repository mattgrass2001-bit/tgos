# TGOS decision records

**As of 2026-12-15.** This file holds the project's decisions between alternatives: what was chosen, why, what was
rejected and why, and what follows from it. It does not say where the work stands; [roadmap.md](roadmap.md) and the
documents it links do. E-0xx numbers are rows of the experiment log in
[DEVELOPMENT.md section 4](../DEVELOPMENT.md#4-experiments--failures). VIRTUAL means a lab VM (QEMU/KVM, OVMF with
Secure Boot, swtpm, emulated VT-d), PHYSICAL means real hardware.

## What a record is

A record describes one decision: its context, the choice, the alternatives that were rejected and why, its
consequences, and links to the code, tests and evidence behind it. A record links to the documents that own the
details instead of repeating them.

- **D-001 to D-009** were written in DEVELOPMENT.md section 3 while the decisions were made. They moved here on
  2026-12-14 word for word. Only their relative links were changed, so that they resolve from `docs/`. Each got a short
  header with its status, the date it was decided and the experiments that support or changed it. Their corrections
  ("Corrected on 2026-12-08: ...") are part of the original text.
- **D-010 onward** were written down on 2026-12-14 from older records: the experiment log, review records, round
  briefs, the threat model and the code. Each record names its sources in its last line; line numbers there refer to
  commit `5c9b454`, the state of `main` the records were written from. Where the sources give no date or no reason,
  the record says so.

## How to add a record

1. Take the next number of the block that was given to your line of work ([CONTRIBUTING.md](../CONTRIBUTING.md), "Record it"), so
   the index may have gaps. Never renumber a record, never reuse a number, and never delete a record.
2. Write these fields: **Status** (accepted; working default, which is still to be confirmed and can be overruled; superseded by D-0xx; partly superseded by D-0xx), **Decided** (the date,
   and where it comes from), **Context**, **Decision**, **Rejected alternatives and why**, **Consequences**,
   **Evidence** (relative links). A record written down after the decision ends with "Written down on DATE from:
   SOURCES". The heading is `### D-0xx` alone, so that links to `#d-0xx` work here, on GitHub and in
   `tools/linkcheck.py`; the title follows in bold on the next line.
3. Add it to the index below.
4. When a new decision replaces an old one, write a new record and change only the old one's status to "superseded by
   D-0xx" or "partly superseded by D-0xx". A wrong fact in a record is corrected in place, with "Corrected on DATE:",
   as D-002 to D-005 and D-009 do.
5. A change that weakens a security invariant needs a record and a test ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 3).

Open decisions that only the maintainer can take are not recorded here until they are taken. They are listed in
[roadmap.md](roadmap.md#what-has-to-be-done-by-hand).

## Index

| ID | Decision | Status | Decided |
|---|---|---|---|
| [D-001](#d-001) | VM platform: WSL2 + QEMU/KVM + OVMF (Secure Boot) + swtpm | partly superseded by D-010 | 2026-12-01 |
| [D-002](#d-002) | Base distribution: Bazzite (Universal Blue), as a bootc-derived image pinned by digest | accepted | 2026-12-01 or 02 |
| [D-003](#d-003) | Protected Gaming Mode is the default boot; "General (developer) mode" is the extra entry | accepted | 2026-12-01 to 03 |
| [D-004](#d-004) | Attestation: purpose-built independent verifier, not Keylime | accepted | by 2026-12-01 |
| [D-005](#d-005) | Physical TPM trust store = Microsoft's signed TrustedTpm package; lenient anchors, strict paths | accepted, amended in place | 2026-12-02 |
| [D-006](#d-006) | `ptrace_scope=1` in Protected Gaming Mode; handhelds are not a protected-by-default target yet | accepted | 2026-12-02 or 03 |
| [D-007](#d-007) | Seal the pre-OS measurements with IMA's `boot_aggregate`; identify the boot path by reference digests | accepted, extended in place | 2026-12-02 |
| [D-008](#d-008) | Epic's Linux path: official launcher and service, no TGOS kernel-parameter change | accepted | 2026-12-03 |
| [D-009](#d-009) | The verdict counts Epic's list, measured command-line integrity and runtime enforcement | accepted | 2026-12-04 |
| [D-010](#d-010) | The lab runs in one container on the TGOS PC, not in WSL | accepted; partly supersedes D-001 | 2026-12-11 |
| [D-011](#d-011) | The lab's disk files take all their space at once; never a sparse file on NTFS | accepted | 2026-12-11 |
| [D-012](#d-012) | Updates come from GitHub's registry, signed with TGOS's own two update keys | accepted | 2026-12-08 |
| [D-013](#d-013) | Image changes land on `dev` first; `main` gets released versions | accepted | 2026-12-09 |
| [D-014](#d-014) | The image's label carries TGOS's release date; its own date field stays the Bazzite base's | accepted | 2026-12-08 and 10 |
| [D-015](#d-015) | The IOMMU domain-type lock drops `CAP_SYS_RAWIO`; no SELinux lock | accepted | 2026-12-02 |
| [D-016](#d-016) | On the development PC: no change to the TPM, and N-08a only right before a restart | accepted | 2026-12-11 |
| [D-017](#d-017) | TGOS's own hardening is reported, not counted in the verdict | accepted | 2026-12-04 |
| [D-018](#d-018) | The vendor submission stays an unsent draft | accepted | not recorded |
| [D-019](#d-019) | The boot path is shim → GRUB → kernel with `kargs.d`, not a signed UKI | accepted | 2026-12-01 |
| [D-020](#d-020) | Lockdown level `integrity`, not `confidentiality` | accepted | by 2026-12-01 |
| [D-021](#d-021) | General-mode entries: a generated block, only for TGOS deployments, chosen for one boot | accepted | 2026-12-01 to 04 |
| [D-022](#d-022) | The NVIDIA image is the same Containerfile on Bazzite's `nvidia-open` base | accepted | 2026-12-03 |
| [D-023](#d-023) | Facts that the attesting machine reports can only add failures | accepted | 2026-12-02 |
| [D-024](#d-024) | K-6: an explicit measured weakening counts even when it is the default; unreviewed words pass | accepted | 2026-12-04 |
| [D-025](#d-025) | Round 4c: the code frozen for 0.1.2, four verifier limits documented instead of fixed | accepted | 2026-12-07 |
| [D-026](#d-026) | The firmware-log rules stay strict; a relaxation for incomplete logs waits for real logs | accepted; decided further by D-107 | 2026-12-08 |
| [D-027](#d-027) | The installer: Anaconda ISO with the image inside; the kickstart writes the protected parameters | accepted | 2026-12-03 and 08 |
| [D-028](#d-028) | An older signed version is accepted: it is the way to take a bad version back | changed by [D-304](#d-304) for the version after 0.1.10; accepted before | 2026-12-08 |
| [D-029](#d-029) | Going back: `hold`, Bazzite's rollback tools closed, no health check of TGOS's own | accepted | 2026-12-08 to 10 |
| [D-030](#d-030) | 0.1.6 was published with known issues | accepted | 2026-12-09 |
| [D-031](#d-031) | Tests record facts, judge them separately, and use the real programs | accepted | 2026-12-03 to 11 |
| [D-032](#d-032) | Device-unique data of real PCs stays out of the public repository | accepted | 2026-12-02 and 08 |
| [D-033](#d-033) | A title is `fully_verified` only after a whole match | accepted | 2026-12-11 |
| [D-034](#d-034) | A first-hand report without a record is listed apart from runs and has no level | accepted | 2026-12-15 |
| [D-036](#d-036) | The automatic updates skip a version that greenboot took back on this PC | accepted | 2026-12-15 |
| [D-040](#d-040) | K-6 judges the measured line as the kernel, systemd, dracut and kmod read it | accepted (amends D-009); UNIT, THEORETICAL for the ports | 2026-12-15 |
| [D-041](#d-041) | The EK pseudonym is computed over the key, version 2 | accepted | 2026-12-15 |
| [D-042](#d-042) | An EK leaf must be for an EK | accepted (extends D-005) | 2026-12-15 |
| [D-043](#d-043) | An EK intermediate must have been valid when it issued its child | accepted (amends D-042) | 2026-12-15 |
| [D-044](#d-044) | Trust anchors from outside the signed package | accepted (extends D-042's trust set); UNIT | 2026-12-15 |
| [D-045](#d-045) | A player's own games are matched with the game list on the PC, by the list's status only | accepted | 2026-12-15 |
| [D-046](#d-046) | `tgos games` reads Epic games from Heroic and legendary; the Windows pre-check names the games to keep on Windows | accepted | 2026-12-15 |
| [D-047](#d-047) | This PC's TPM and faulty TPM firmware are shown, not judged | accepted | 2026-12-15 |
| [D-048](#d-048) | Known firmware flaws of the board and the TPM are shown, not judged, and only as far as a source states them | accepted | 2026-12-15 |
| [D-049](#d-049) | Vendors get short briefs; the long submission is their annex, and nothing is sent without a separate decision | accepted (drafts) | 2026-12-15 |
| [D-050](#d-050) | A fix that gives something up is an opt-in file in the person's settings, not a default of the image | accepted | 2026-12-15 |
| [D-051](#d-051) | The check of the game drives is read-only and does not set up mounts | accepted | 2026-12-15 |
| [D-052](#d-052) | One core dump is cut at 2 GiB; nothing is changed for memory pressure or the DualSense touchpad | accepted | 2026-12-15 |
| [D-053](#d-053) | `game-performance`, a command from CachyOS guides, is a stand-in that starts the game and does not switch a power profile | accepted | 2026-12-15 |
| [D-054](#d-054) | No tuning change without a measurement; the measuring tool decides the level and refuses what it cannot compare | accepted | 2026-12-15 |
| [D-090](#d-090) | No SELinux policy module for old Source engine games; the image keeps the base's SELinux as it is | working default; not confirmed yet | 2026-12-15 |
| [D-091](#d-091) | The `game-performance` stand-in, three defaults that give something up, no DualSense rule and no NVIDIA cleanup variable stay as they are | working default; not confirmed yet | 2026-12-15 |
| [D-055](#d-055) | An AMD card that amdgpu would power down through ATPX on a desktop stays powered (udev rule) | accepted | 2026-12-15 |
| [D-056](#d-056) | The health of SATA disks is read once at each start of Protected Gaming Mode, before the capability lock | accepted | 2026-12-15 |
| [D-057](#d-057) | Game controller input counts as desktop activity, through a small user service, not KWin's own plugin | accepted | 2026-12-15 |
| [D-060](#d-060) | A loaded update gets the kernel parameters of its `kargs.d` also on the `rpm-ostree` path | accepted | 2026-12-15 |
| [D-061](#d-061) | At a shutdown during an update, the check for failed versions waits for rpm-ostree's service | accepted | 2026-12-15 |
| [D-065](#d-065) | A release candidate is pinned on a branch `release/...` and built there, not as a build of `dev` | accepted | 2026-12-15 |
| [D-066](#d-066) | A CA restricted to `2.23.133.8.12` may issue EK certificates, but only under Intel's On-Die CA | accepted | 2026-12-15 |
| [D-062](#d-062) | One desktop notice at the login when this start does not meet the anti-cheat requirements | accepted | 2026-12-15 |
| [D-063](#d-063) | From stock Bazzite to TGOS: a program of its own writes TGOS's update rule, then `bootc switch` | accepted | 2026-12-15 |
| [D-070](#d-070) | Plain `http://` to a loopback verifier only when root or the agent's own user owns the answering socket | accepted | 2026-12-15 |
| [D-071](#d-071) | rpm-ostree asks for an administrator's password before it changes what the next start runs, or keeps root's update from it | accepted; UNIT | 2026-12-15 |
| [D-072](#d-072) | The update keys stay in `/etc` and are put back from the image's copy at every start | accepted; UNIT | 2026-12-15 |
| [D-073](#d-073) | The dashboard starts its units through a pkexec trigger with one word, not through a polkit rule for `manage-units` | accepted | 2026-12-15 |
| [D-074](#d-074) | Attestation files named on the command line are untrusted; the pkexec dialog for `tgos` shows the command line; programs by absolute path | accepted | 2026-12-15 |
| [D-075](#d-075) | Keyboards and mice lose the tag `uaccess` before systemd gives it; a hidraw node by its report descriptor | accepted | 2026-12-15 |
| [D-076](#d-076) | input-remapper's service: only root owns its bus name, only root and `wheel` call it | accepted | 2026-12-15 |
| [D-077](#d-077) | A Valve controller keeps a hidraw node that also declares lizard mode's keyboard; no other exception by maker | accepted | 2026-12-15 |
| [D-078](#d-078) | A PCR 2 or PCR 4 measurement on Microsoft's dbx list fails K-1, whatever the PC's own dbx holds; the optional revocations count too | accepted; UNIT | 2026-12-15 |
| [D-080](#d-080) | Microsoft's 2023 Secure Boot certificates in the firmware are shown, not judged, and counted only by their exact bytes | accepted | 2026-12-15 |
| [D-081](#d-081) | The firmware's dbx is compared with Microsoft's signed updates, the optional revocations kept apart, and shown, not judged | accepted | 2026-12-15 |
| [D-085](#d-085) | A person goes back from a bad update with one command, and only the version left is skipped | accepted | 2026-12-15 |
| [D-086](#d-086) | At a shutdown without rpm-ostree's service, bootc says what was loaded, and ostree keeps a listed version out of the boot menu | accepted | 2026-12-15 |
| [D-087](#d-087) | A flag that a later Anaconda renames loses the kernel-key pages, but keeps the page for a missing password | accepted | 2026-12-15 |
| [D-088](#d-088) | A take-back version gets a date no older than the bad version's, through a date floor in `lab/bases.sh` | accepted | 2026-12-15 |
| [D-089](#d-089) | Before greenboot's check, TGOS clears greenboot's update trigger when the update it names never reached the boot menu (amends D-086) | accepted | 2026-12-15 |
| [D-095](#d-095) | What publishers say about Secure Boot, a TPM or attestation is recorded per title, with its source, and changes no status | accepted | 2026-12-15 |
| [D-096](#d-096) | `tgos games` shows the publishers' statements and points to `tgos status`; the dashboard puts this PC's checks next to each, never green unless measured here on a physical PC | accepted | 2026-12-15 |
| [D-097](#d-097) | The upstream proposals of roadmap task 8 are RFC kernel patches: a lockdown gate on switching IOMMU groups to identity, and an IMA record of the IOMMU state, after a fix for a crash that their tests found | accepted | 2026-12-15 |
| [D-098](#d-098) | The repository is under the Apache License 2.0, copyright "The TGOS Authors"; other people's files keep their own terms | accepted | 2026-12-15 |
| [D-100](#d-100) | The installer ISO that the release run of 0.1.8 recorded is published on GitHub in parts, and GitHub's attestation signs that the joined parts are that file | accepted | 2026-12-15 |
| [D-105](#d-105) | A CA that carries DICE evidence issues EK certificates only with the EK purpose, or under Intel's own anchors | accepted (narrows D-042's accepted risk 1); UNIT | 2026-12-15 |
| [D-106](#d-106) | The verdict counts K-10 on TGOS protected boots: the kernel and the initrd of a published release, by PCR 4 and PCR 9 digests | accepted; UNIT and VIRTUAL vectors | 2026-12-15 |
| [D-107](#d-107) | A firmware log that does not replay in a PCR the policy never reads still fails MB-1, but no longer hides the other checks | accepted; UNIT | 2026-12-15 |
| [D-108](#d-108) | The development verifier keeps at most 1 GiB of evidence and results and rotates its audit log: the oldest records go first | accepted; UNIT | 2026-12-15 |
| [D-110](#d-110) | At the login, one desktop notice says that greenboot took an update back, or that GRUB started the previous version instead of it | accepted; "no button" amended by [D-156](#d-156) | 2026-12-15 |
| [D-111](#d-111) | `ujust tgos-updates status` says in words what updates do on this PC, and changes nothing | accepted; UNIT | 2026-12-15 |
| [D-112](#d-112) | TGOS starts greenboot's count of starts at the shutdown that writes an update into the boot menu, so that a first start that never reaches the health check is counted too | accepted; UNIT; VIRTUAL (E-204, one lab VM run); the count on one PC (E-492, E-497), a way back not | 2026-12-15 |
| [D-113](#d-113) | Where greenboot is installed, only greenboot's health check says that a start went well: Fedora's two-minute boot-success timer does not run | accepted; UNIT; VIRTUAL (E-207); not on a PC | 2026-12-15 |
| [D-114](#d-114) | The installer ISO gets Fedora's graphics firmware through bootc-image-builder's own definitions, copied byte for byte with three packages added (a fourth since E-272), and its build stops when the firmware is not in the ISO | accepted; UNIT; a lab build passed and an unattended install worked in a VM (VIRTUAL); a real PC **[UNTESTED]** | 2026-12-16 |
| [D-115](#d-115) | Pin the deployment on protected boots with TGOS's own initramfs: fs-verity required and the composefs digest measured into PCR 11 between systemd's initrd barriers (option B of the feasibility note) | accepted; built (0.1.9) (E-258, UNIT), the lab VM run E-231 VIRTUAL; K-11 still not counted | 2026-12-15 |
| [D-116](#d-116) | Do not take systemd's signed TPM reports as attestation input now: systemd 262 has no nonce, leaves PCRs 6, 8 and 10 out and does not bind its key to the EK; look again when the base has systemd 263 | accepted; THEORETICAL (source read) | 2026-12-16 |
| [D-117](#d-117) | A platform key that is a known test key (PKfail) makes SB-1 a WARN, not a FAIL: what such a key enrols shows in SB-2 and K-1 when it is used | accepted; UNIT (synthetic logs) | 2026-12-16 |
| [D-118](#d-118) | The verifier refuses a TPM key with ROCA's fingerprint: an RSA EK makes TPM-1 fail, an RSA AK ends the session; whatever the TPM's maker | accepted; UNIT (simulated TPM with real ROCA-form keys) | 2026-12-16 |
| [D-119](#d-119) | The verifier refuses a TPM certificate that its issuer revoked, from a revocation list stored with the trust set and made from the makers' CRLs; it fetches nothing | accepted; UNIT (throw-away keys; the list made from CRLs fetched on 2026-12-16) | 2026-12-16 |
| [D-120](#d-120) | The verifier accepts only RSA attestation keys: an elliptic-curve AK is refused, because the ECDSA and ECSchnorr signing of Intel's fTPM and ST33 TPMs before their fixes gives the key away (TPM-Fail) | accepted; UNIT (a simulated TPM with an ECDSA AK through the real verifier) | 2026-12-16 |
| [D-121](#d-121) | A verifier check, K-11, reads which deployment the initrd reported in PCR 11 (D-115); it is shown and not counted, and it passes only for an initrd that a lab run showed to measure the deployment | accepted; UNIT (simulated logs and a simulated TPM through the real verifier); no release measures a deployment yet | 2026-12-16 |
| [D-122](#d-122) | The protected entry turns systemd's import of system credentials off (`systemd.import_credentials=no`); K-6 counts a word that switches it back on, and not yet the word's absence | accepted; UNIT (source reading and the real evaluation of measured lines); VIRTUAL (E-242, one lab VM run); not on a PC | 2026-12-16 |
| [D-123](#d-123) | The verifier takes only the TCG RSA 2048 endorsement key of template L-1, so one TPM has one `ek_pseudonym` where the quote's qualifiedSigner is checked (amended by E-251) | accepted; UNIT (the real verifier, simulated TPM keys; the lab's VIRTUAL EKs are L-1); the check accepted the development PC's Intel PTT key as L-1 (PHYSICAL, E-280); a whole `dev` verifier session accepted it (PHYSICAL, E-282); the refusal of another template on real hardware **[UNTESTED]** | 2026-12-16 |
| [D-124](#d-124) | K-10 fails when PCR 8 names `gfxterm` or `normal_exit`, and when an initrd file is not on the kernel's local device | accepted; UNIT on VIRTUAL vectors; GRUB's side read in its source (THEORETICAL); PHYSICAL once: K-10 passed on the development PC's real GRUB configuration (E-282) | 2026-12-16 |
| [D-125](#d-125) | K-10 requires a command line on which a kernel without its initrd cannot reach user space: every `root=` by UUID or label, `rootfstype=` only btrfs, xfs or ext4, no `initrd=` or `initrdmem=` | accepted; UNIT on VIRTUAL vectors; GRUB's and the kernel's side read in their sources (THEORETICAL); PHYSICAL once: K-10 passed on the development PC's measured command line (E-282) | 2026-12-16 |
| [D-126](#d-126) | The image build and `tools/bootfiles.py add` refuse a kernel built without an option that a check's PASS takes for granted (module signing, the early lockdown LSM, sysctl, the BPF LSM, both IOMMU drivers, KASLR) | accepted; UNIT; the real configs of 0.1.7, 0.1.8 and the next bases pass | 2026-12-16 |
| [D-127](#d-127) | A version is released only when the kernel its boot-files entries name has been examined: the early words, the initcalls and the parameter sweep of that very kernel are in `tests/fixtures/kernel/`, so K-6's completeness tests run on it | accepted; UNIT; the kernels of 0.1.6, 0.1.7 and 0.1.8 have them, and 7.3.9-ogc1.1 for the version after 0.1.9 | 2026-12-16 |
| [D-128](#d-128) | `tgos verify-result --require-met` and `--require-pass CHECK` let a relying party ask for the verdict `met` on a physical TPM and for single checks; a required check counts only as `pass` on a basis the TPM binds, never on the attester's word | accepted; UNIT, also on the real verifier's results for the genuine 0.1.8 boot vectors (VIRTUAL) | 2026-12-16 |
| [D-129](#d-129) | On protected starts TGOS's initramfs drops `CAP_SYS_RAWIO` from PID 1's bounding set before udev, dracut's hooks and the boot splash, and measures the deployment as pinned only where no process kept it, so K-11's pass shows the IOMMU domain type lock that an `/etc` mask could switch off unseen | accepted; UNIT, lab VM VIRTUAL (E-264's cases on `cb3eb86`); no debugfs or configfs in Protected Gaming Mode | 2026-12-16 |
| [D-130](#d-130) | From the initramfs until greenboot's check has passed, a kernel panic restarts the PC after 30 s instead of leaving it stopped, so GRUB's count of failed starts (D-135) goes on by itself; after a passed check the system's own setting comes back | accepted; UNIT, lab VM VIRTUAL (four panics restarted after 30 s, on `cb3eb86`) | 2026-12-16 |
| [D-131](#d-131) | `tgos verify-result --require-min-release VERSION` lets a relying party refuse a PC whose kernel and initrd (K-10's match) only releases older than VERSION shipped, a rollback to a known kernel, without waiting for every verifier's list to withdraw them | accepted; UNIT | 2026-12-16 |
| [D-132](#d-132) | The image build and `tools/bootfiles.py` take a kernel's config file only when it is byte for byte the config the kernel carries inside (`CONFIG_IKCONFIG=y`), so the options D-125 and D-126 judge are that kernel's | accepted; UNIT, and both published 0.1.8 images read (their kernel passes) | 2026-12-22 |
| [D-133](#d-133) | Check K-12, shown and not counted, names every kernel module that a protected boot read for loading that is not a file of a TGOS release (IMA's list against a reference list per kernel build, `data/reference/kernel-modules.json`); `ima_policy=critical_data` on the protected entry for `init_module()` | parts 1-3 built (E-374, E-375, UNIT; `warn` on the recorded 0.1.8 boot, VIRTUAL; no start with `ima_policy=critical_data` run) | 2026-12-22 |
| [D-134](#d-134) | A release can withdraw one of its own kernel modules (`withdrawn_modules`: the SHA-256 of its file and contents, with a reason, written by `tools/kernelmodules.py withdraw`); K-12 then names it where a protected start read it, and a withdrawal in any list wins (`TGOS-REV-1`) | accepted; UNIT; one module withdrawn: `tls.ko` of 7.3.6 (D-220) | 2026-12-22 |
| [D-135](#d-135) | TGOS counts the next starts of the running version at every shutdown with nothing loaded, so that GRUB starts the previous version after four starts that stop before greenboot's check (a Protected Gaming Mode start that cannot check its files) | accepted; UNIT; a VM run pending | 2026-12-16 |
| [D-140](#d-140) | A release meets D-135's condition in two steps: K-10's pass and `met_on_virtual_tpm` on a counted protected start of the release build in the lab before the tag, and K-10's pass and `met` on the development PC before `stable` moves | accepted; both steps passed for 0.1.9 and for 0.1.10 | 2026-12-22 |
| [D-145](#d-145) | On mains power TGOS keeps the PC's analog sound chip awake with a script that Bazzite's TuneD profiles include; no profile name of TGOS's own is saved in `/etc`, and HDMI chips are left out | accepted; UNIT, and the base's own TuneD on made-up chips | 2026-12-22 |
| [D-146](#d-146) | A PlayStation controller's sound devices get a lower priority than every other one; they are not hidden or switched off | accepted; UNIT, and the base's own WirePlumber with made-up devices | 2026-12-22 |
| [D-147](#d-147) | Mouse acceleration and push-to-talk outside the window stay as KDE sets them; the page says where the switches are, and there is no `ujust` tweak | accepted; the files read in the base | 2026-12-22 |
| [D-150](#d-150) | A title that an anti-cheat opens only for Valve's SteamOS stays pending, is named as such, and TGOS never says it is SteamOS to get in | accepted; UNIT | 2026-12-22 |
| [D-151](#d-151) | An open Linux path needs Valve's newest saved report on SteamOS and a second sign beyond SteamOS; "kernel-level" on a Steam page does not decide; the validator checks what a machine can check | accepted; UNIT | 2026-12-22 |
| [D-155](#d-155) | The dashboard's page Updates shows what updates do on this PC and goes back to the version before with a button, through the same program and plan as `ujust tgos-updates back` | accepted; UNIT | 2026-12-22 |
| [D-156](#d-156) | The first healthy start of a newer TGOS version is told in a login notice, and every update notice opens the page Updates | accepted; UNIT | 2026-12-22 |
| [D-157](#d-157) | An older version is pinned at the shutdown when a change of the running one would push it out, and the pin goes at the next update | accepted; UNIT | 2026-12-22 |
| [D-158](#d-158) | After GRUB's fallback TGOS itself makes the running version the boot menu's first entry, and takes the failed version's name from greenboot's line | accepted; UNIT | 2026-12-22 |
| [D-160](#d-160) | A disk or partition gets 90 s to appear at the start, systemd's own default, instead of Fedora's 45 s | accepted; UNIT | 2026-12-22 |
| [D-161](#d-161) | TGOS ships `/etc/default/grub` with one line, so that a boot menu written by Bazzite's own commands does not name `gfxterm` and keeps the verdict | accepted; UNIT | 2026-12-22 |
| [D-162](#d-162) | When greenboot names no update at a shutdown although one is loaded, TGOS sets greenboot's trigger with the name that bootc gives | accepted; UNIT; VIRTUAL in a lab VM | 2026-12-22 |
| [D-163](#d-163) | A daily update that `uupd` refused to run is tried again an hour later by a timer of its own | accepted; UNIT | 2026-12-22 |
| [D-164](#d-164) | When the installer left only the router as time server, Fedora's servers are asked too, without changing `/etc/chrony.conf` | accepted; UNIT | 2026-12-22 |
| [D-165](#d-165) | Faults of other projects are fixed as patches for those projects; TGOS does not carry the patched packages | accepted | 2026-12-22 |
| [D-175](#d-175) | A signed result that lies more than five minutes in the reader's future is not current ("early"); the verifier counts a session's age without the wall clock, and gives no result that it cannot record | accepted; UNIT | 2026-12-22 |
| [D-176](#d-176) | TGOS settles a count of starts at every start, starts the next count right after greenboot's check instead of at the shutdown only, and never lets a count end in a version that never passed the check on this PC | accepted; UNIT, GRUB's part VIRTUAL; a VM run pending | 2026-12-22 |
| [D-177](#d-177) | A new pair of update keys comes with a version that a key of the pair before signs; an old key that is not stolen signs along; version tags stay | accepted; VIRTUAL with test keys; no real key was changed | 2026-12-22 |
| [D-178](#d-178) | KDE's cache folder gets btrfs's attribute C (changed in place), so that the desktop opens on a full disk | accepted; UNIT with the image's own Plasma | 2026-12-22 |
| [D-179](#d-179) | TGOS writes boot files to a shared EFI partition only when they fit: the installer asks for 30 MB there, and an update of the boot loader is put off without room | accepted; VIRTUAL | 2026-12-22 |
| [D-180](#d-180) | TGOS's initrd measures the start's security state into PCR 11 (lockdown, security modules, module signatures, the kexec latch, the IOMMU groups' types, PCI devices without a group), once no process can hold CAP_SYS_RAWIO; check K-13 shows it, not counted (`TGOS-MB-4`) | accepted; VIRTUAL; no PC has measured it | 2026-12-22 |
| [D-181](#d-181) | `tgos attest` sends the firmware's events that name the PC without their data (GPT, boot entries, handoff tables, PCR 1, 3, 5 and 6), and an image's device path only as far as the checks show it; signed results hide the file-system identifiers of GRUB's text (`TGOS-PRIV-1`) | accepted; 0.1.9 | 2026-12-22 |
| [D-182](#d-182) | `tgos attest` keeps one attestation key per verifier, so the results of two verifiers name two AKs (`TGOS-PRIV-1`) | accepted; 0.1.9 | 2026-12-22 |
| [D-183](#d-183) | A listed GRUB build that lacks published security fixes stays accepted by K-1; SB-5 shows what it lacks, not counted | accepted; 0.1.9 | 2026-12-22 |
| [D-184](#d-184) | A signed result carries no TPM clock or counter, no digest over PCR 0 to 9 and no subject of the EK certificate or of a CA that the TPM supplied; the verifier's audit log keeps the clock and the seal (`TGOS-PRIV-1`) | accepted; 0.1.9 | 2026-12-22 |
| [D-365](#d-365) | The TPM itself certifies the attestation key with three one-time keys of the verifier, because the credential alone proves nothing on a TPM with CVE-2026-6726 (key proof) | accepted, for 0.9; UNIT | 2026-12-23 |
| [D-366](#d-366) | An answer to the verifier has 30 seconds instead of 120, against CVE-2026-6727 | accepted, for 0.9; UNIT | 2026-12-23 |
| [D-367](#d-367) | Which TPM firmware has the flaws of August 2026 is told in words and never decides; a version nobody names leads to nothing else | accepted, for 0.9; UNIT | 2026-12-23 |
| [D-190](#d-190) | No made-up microphone in the image for games that crash without one | working default; not confirmed yet | 2026-12-22 |
| [D-195](#d-195) | A copy of the system's disk that is connected too is told at each login; TGOS does not choose between the two | accepted; UNIT | 2026-12-22 |
| [D-196](#d-196) | An old installation's boot loader (KI-233) waits for the base's newer bootupd; TGOS does not move the menu itself | accepted; VIRTUAL | 2026-12-22 |
| [D-197](#d-197) | Runs of days in a VM that moves between GitHub's machines: the hours in which it runs count for the 1.0 criteria | accepted | 2026-12-22 |
| [D-198](#d-198) | With less than 64 MB free on a btrfs, the journal of a start stays in memory | accepted; VIRTUAL | 2026-12-22 |
| [D-199](#d-199) | 0.9 needs everything that the project can test by itself, the rest is left for 1.0; and when testing ends | accepted | 2026-12-23 |
| [D-200](#d-200) | Games of every launcher are recognised by the store's id, then by their whole name; a Wine prefix is read when a launcher names it | accepted; extends D-046 | 2026-12-22 |
| [D-201](#d-201) | A launcher's database is read from a copy, all launchers together get a time limit, and Steam's games never wait for them | accepted | 2026-12-22 |
| [D-205](#d-205) | The image leaves the desktop without a share of the graphics card's memory until a test on a real card has shown what a share does | done: the test ran (E-444), and D-206 follows from it | 2026-12-22 |
| [D-206](#d-206) | The desktop gets the same right to the graphics card's memory as the games: a user service writes the whole card into `session.slice/dmem.low` at each login | accepted | 2026-12-22 |
| [D-207](#d-207) | On the development PC the heavy test of a full card is not repeated while other work runs there; the test with tearing uses a gentle filler in a slice of its own | accepted; the gentle test ran (E-446) | 2026-12-22 |
| [D-208](#d-208) | TGOS leaves KWin's screen tearing on and prepares no change for KWin | accepted; checked again after the test with tearing (E-446), no change | 2026-12-22 |
| [D-210](#d-210) | An update that did not get into the boot menu is told at the login, on the Updates page and in `status`, with the reason | accepted | 2026-12-22 |
| [D-211](#d-211) | The help screen for the kernel's key opens by itself also while an update is pending: it is GRUB's second fallback, after the other version | accepted | 2026-12-22 |
| [D-212](#d-212) | greenboot's line for the login is kept in memory, so that a full disk does not end the start-up check before it began | accepted | 2026-12-22 |
| [D-213](#d-213) | An update that is loaded in a start whose check did not run gets a count of its own when the running version has one | accepted | 2026-12-22 |
| [D-214](#d-214) | A protected start requires fs-verity only for a deployment that carries a mark: `tgos-verity-migrate` has seen every file of it with fs-verity. An update gets the mark while it waits for its restart | accepted | 2026-12-22 |
| [D-215](#d-215) | TGOS baseline 1: 19 checks passed on a basis the TPM binds, and no failure the attester reports; every signed result judges it, and `tgos verify-result --require-baseline 1` asks for it; a released version never changes | accepted; 0.1.9 | 2026-12-22 |
| [D-216](#d-216) | Version 2 of the initrd's posture word names the devices of identity groups, and K-13 exempts an AMD APU's GPU as IO-1 does, once its driver has registered a card | accepted | 2026-12-22 |
| [D-217](#d-217) | The boot loader is updated where db lacks Microsoft UEFI CA 2023 when the update changes no file the firmware checks: bootupd's check is skipped only when every file but GRUB is on the EFI partition already, byte for byte | accepted | 2026-12-22 |
| [D-218](#d-218) | TGOS's evidence goes to other verifiers as tpm2-tools' files, checked by a tool without TGOS's code; a withheld firmware event keeps an empty header that tpm2-tools reads | accepted; UNIT | 2026-12-22 |
| [D-219](#d-219) | The state that the published initrd measured into PCR 11 decides K-2 to K-5, IO-1 and IO-2: one that contradicts a check fails it whatever is reported, one that meets it takes the attester's report out of a remote pass | accepted; UNIT | 2026-12-22 |
| [D-220](#d-220) | TGOS's image keeps programs from making the kernel load `tls` (CVE-2026-145930, "Dirty Wrap") and the protocols SCTP, RDS, RxRPC and PF_KEY: `blacklist` lines, a check in the build, and `tls.ko` of 7.3.6 withdrawn; a network bond stops working | accepted; VIRTUAL | 2026-12-22 |
| [D-221](#d-221) | No program without root brings one of 89 rarely used modules into the kernel, and TLS and bonding stay closed with the fixed kernel too | accepted, for the version after 0.1.9; VIRTUAL | 2026-12-22 |
| [D-222](#d-222) | Only root may use io_uring, and memory addresses are drawn from the largest range | accepted, for the version after 0.1.9; VIRTUAL on the base with kernel 7.3.9, Steam's start and a Proton among it | 2026-12-22 |
| [D-223](#d-223) | No program without root brings ESP, AH or IPComp (IPsec) into the kernel | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-224](#d-224) | No program without root brings the firewall's rarely used parts into the kernel | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-235](#d-235) | The driver of CDEmu's virtual drives, with which any program could make up a disk, and 12 rare file systems stay out of the kernel | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-236](#d-236) | Only root asks systemd's image mounter | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-237](#d-237) | The mainboard's I2C and SMBus buses belong to root, until the PC's owner opens them or has OpenRGB | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-239](#d-239) | An administrator's password before root opens USB devices, changes the firewall, or stops the daily update for a program | accepted, for the version after 0.1.10; VIRTUAL for the whole PC, UNIT for the rules | 2026-12-22 |
| [D-240](#d-240) | Waydroid's service of root waits until the PC's owner has set Waydroid up, only root and `wheel` call `ratbagd` or change something at `cardwired`, and the build stops at a service on the bus that nobody has read | accepted, for the version after 0.1.10; VIRTUAL (10 of 10 checks in a VM; with 0.1.8 four of them fail) | 2026-12-22 |
| [D-241](#d-241) | A small guard in the kernel leaves Android's driver `binder` to root and Waydroid | accepted for the version after 0.1.10 |
| [D-242](#d-242) | No program shares files with the other computers of a network by itself: Passim is off and fwupd does not ask for it | accepted for the version after 0.1.10 |
| [D-243](#d-243) | Protected Gaming Mode refuses `ryzen_smu`, a signed driver that hands root the processor's registers, by a measured word; nothing loads it by itself any more | accepted for the version after 0.1.10 |
| [D-244](#d-244) | `ptrace_scope=1` in General Mode too: a program attaches only to programs that it started | accepted for the version after 0.1.10 |
| [D-260](#d-260) | Only root and the group `kvm` open the kernel's helpers for virtual machines, and no program makes the kernel load their sockets | accepted for the version after 0.1.10; VIRTUAL | 2026-12-22 |
| [D-262](#d-262) | On a Wi-Fi network without a password the firewall lets nobody in to games and programs | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-22 |
| [D-263](#d-263) | Only root asks systemd's services for containers, virtual machines, images and disks, and every open socket among the base's units is on a list that was read | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-22 |
| [D-264](#d-264) | Performance counters, the kernel's encryption service, multipath TCP, and network tools in user namespaces are closed to programs without root, by small guards in the kernel | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-340](#d-340) | A judge sees which published repairs the started kernel lacks: K-15, shown and not counted; `--require-fixes DAYS` is a relying party's own limit | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-341](#d-341) | Network parts that programs reach in networks of their own (tunnels in routes, queues of the firewall, more kinds of devices) are closed there by the guards | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-342](#d-342) | A newer Bazzite is noticed the same day by a program, put under TGOS in one step, and can be released alone with a short test plan; TGOS builds no kernel of its own | accepted; UNIT | 2026-12-23 |
| [D-266](#d-266) | systemd's home areas and the helper for Kerberos networks start only on a PC that uses them | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-267](#d-267) | `systemd-resolved` does not ask every computer of a network for a name | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-268](#d-268) | Twelve programs more lose rights of root that no program of the image needs | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-269](#d-269) | The TPM opens an encrypted disk with a PIN, and no initramfs is built on the PC for it | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-270](#d-270) | The PC does not obey ICMP redirects, and the numbers in programs' filters are hidden | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-271](#d-271) | An SD card is mounted when the PC is unlocked, not before | accepted for the version after 0.1.10; VIRTUAL (developer build) | 2026-12-23 |
| [D-272](#d-272) | Only root and the group `render` use the AI processor | accepted for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-273](#d-273) | A USB device that is plugged in while the PC is locked waits until it is unlocked, except keyboards, mice and hubs | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-274](#d-274) | PCI Express and Thunderbolt devices that are plugged in while the PC is locked wait too, except bridges and USB controllers | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-275](#d-275) | SD cards, devices in the card slot, memory sticks and FireWire devices that are plugged in while the PC is locked wait too | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-276](#d-276) | While the PC is locked the kernel asks no empty card reader or DVD drive for a new card or disc | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-277](#d-277) | input-remapper's helper of root opens only pipes that belong to the person, and writes no file; `pkexec` runs only the two commands that the window needs | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-278](#d-278) | Shells run Homebrew's programs only for the account that Homebrew's folder belongs to, and `sudo` does not look for programs there | accepted for 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-279](#d-279) | The daily update leaves Homebrew's programs to a service that is never root | accepted for 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-301](#d-301) | Sunshine's virtual display gets a network that leads nowhere | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-300](#d-300) | A program of TGOS makes Steam's folders on an SD card, and follows no link there | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-303](#d-303) | A keyboard that was plugged in while the PC was locked is named in a message after the unlocking | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-304](#d-304) | An older version does not come by itself as an update; a bad version is taken back by a new one with a higher number | accepted for the version after 0.1.10, changes [D-028](#d-028); shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-305](#d-305) | TGOS asks what the address names before an update, and downloads nothing that it would remove again | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-306](#d-306) | `wpa_supplicant` and `avahi-daemon`, which read what strangers send, keep only the rights they use | accepted for the version after 0.1.10; shown in a VM (VIRTUAL) | 2026-12-23 |
| [D-320](#d-320) | Only `tgos-verity-migrate` switches fs-verity on; the programs that load an update do not any more, so a restart or Ctrl+C may stop them at any moment | accepted for 0.9; VIRTUAL (E-620) | 2026-12-23 |
| [D-371](#d-371) | The program that holds new devices back at a locked PC is never given up, and after a failure only an open screen lets them in | accepted for the version after 0.1.10, changes [D-273](#d-273), point 5; VIRTUAL, **[UNTESTED]** on a PC | 2026-12-23 |
| [D-372](#d-372) | The PC's way to sleep does not wait until new devices are held back | accepted for the version after 0.1.10, a limit of [D-273](#d-273) | 2026-12-23 |
| [D-225](#d-225) | 0.1.9 keeps the Bazzite base of 0.1.8 (kernel 7.3.6, GRUB 2.12-83); the newer base with kernel 7.3.9 and the fixed GRUB 2.12-84 is the first work for 0.1.10 | accepted | 2026-12-22 |
| [D-226](#d-226) | 0.1.9 is released with the slow minutes of its first start (fs-verity for every file); the development PC's first start says whether `stable` may move | accepted | 2026-12-22 |
| [D-230](#d-230) | The build has bootupd write its record of the boot loader again when the base's record does not name the GRUB and shim that the base carries, so that the newer GRUB reaches PCs | accepted, for the version after 0.1.9 | 2026-12-22 |
| [D-231](#d-231) | Every program that runs with root's rights for whoever starts it is on a list that was read; two of the base's lose those rights, and a new one stops the build | accepted, for the version after 0.1.9; UNIT | 2026-12-22 |
| [D-232](#d-232) | The base's rule that keeps HDMI and DisplayPort sound awake stays as Bazzite has it | accepted, for the version after 0.1.9 | 2026-12-22 |
| [D-233](#d-233) | 0.1.10 is made on Bazzite 45.20261221 with kernel 7.3.9 now: without the driver for Fanatec wheels, and with a freeze on some ASUS boards named at the top of its notes | accepted | 2026-12-22 |
| [D-234](#d-234) | greenboot's health check starts after TuneD, so that TuneD does not wait for the lock of greenboot's way back | accepted, for the version after 0.1.9 | 2026-12-22 |
| [D-280](#d-280) | While a game runs, its memory stays out of the swap, and a program that would take the last of the memory gets a limit | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-281](#d-281) | Work on a PC that people use has a memory limit that the kernel enforces: `tools/capped.sh` for commands, 7 GiB for the lab, no lab during a game, and the project's programs go first | accepted | 2026-12-22 |
| [D-282](#d-282) | When the kernel ends one process for lack of memory, Steam and its games go on; other apps end as a whole | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-285](#d-285) | A protected layer under the kernel, like Windows' memory integrity: TGOS waits for upstream and builds none of its own; three events reopen the question | accepted; a trial in VMs only; its first event made stricter by D-286 | 2026-12-23 |
| [D-286](#d-286) | A layer under the kernel, second round: still wait; the rule for right changes is kept as a lab tool, and what upstream must have is named more exactly | accepted; trials in VMs only | 2026-12-23 |
| [D-238](#d-238) | The walk that gives files fs-verity goes by inode, rests after each sync and fits its portions to the disk | accepted, for the version after 0.1.9; VIRTUAL | 2026-12-22 |
| [D-250](#d-250) | After the health check a kernel panic restarts the PC after 10 s, and the end of its log is kept in the firmware and becomes a report; both or neither, and at most three times without a shutdown in between | accepted, for the version after 0.1.10; UNIT, VIRTUAL | 2026-12-22 |
| [D-251](#d-251) | One notice after the login says what happened, once for each crash and user; a report for everyone holds fixed words, the log is for administrators | accepted, for the version after 0.1.10; UNIT, VIRTUAL | 2026-12-22 |
| [D-255](#d-255) | One saved format and one page of the dashboard, Problems, for everything that went wrong: a game that closed, a crash of the PC | accepted, for the version after 0.1.10; UNIT | 2026-12-22 |
| [D-256](#d-256) | Why a game closed is read from log files after its end; no process of a game or an anti-cheat is opened, watched or changed | accepted, for the version after 0.1.10; UNIT | 2026-12-22 |
| [D-257](#d-257) | The explanation says how it knows: written down, known about the game, likely, or not known; TGOS's checks are never shown as the game's, and a likely reason gets a notice only in the first two minutes | accepted, for the version after 0.1.10; UNIT | 2026-12-22 |
| [D-258](#d-258) | The dashboard shows checks that do not count, and a PC without a verifier, in plain words: grey only where no PC can pass the check yet, a note for a real gap; the results themselves do not change | accepted, for the version after 0.1.10; UNIT, the pages drawn with GTK 4.14 | 2026-12-22 |
| [D-345](#d-345) | In Protected Gaming Mode the kernel lets no program read another one's memory, root's programs included, and the measured record of the start says whether that guard is in | accepted for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-346](#d-346) | What the guard of the memory leaves open to an administrator, and why; the exception for Easy Anti-Cheat's service | accepted for the version after 0.1.10 | 2026-12-23 |
| [D-347](#d-347) | Only a debugger writes to read-only memory through `/proc/PID/mem` in Protected Gaming Mode | accepted for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-348](#d-348) | Nobody mounts debugfs in Protected Gaming Mode, where AMD's graphics driver shows root the card's memory | accepted for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-325](#d-325) | The dashboard opens in a simple view in everyday words; the switch "Advanced" shows every check and its proof, and is remembered. The simple view is never milder than the result, and it cuts no advice | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-326](#d-326) | What a player reads in the dashboard, its notices and `tgos why` is short and casual ("It's on"); the top of the simple view has at most four short sentences | accepted, for the version after 0.1.10 | 2026-12-23 |
| [D-330](#d-330) | A start without TGOS's mark on the measured line is no longer `met`: nothing then says which kernel and initrd ran, so K-10 is unknown there, on every system | accepted, for the version after 0.1.10; amends D-009 and D-106; UNIT | 2026-12-23 |
| [D-331](#d-331) | A PC's own report of its IOMMU and BPF LSM no longer makes a pass: the record that the initrd of 0.1.9 and later writes decides, and 0.1.6 to 0.1.8 are believed until 2027-01-21 | accepted, for the version after 0.1.10; amends D-219 and D-121; UNIT | 2026-12-23 |
| [D-332](#d-332) | A listed GRUB with published flaws can be refused from a day on, at the earliest 30 days after a stable version that brings a repaired one; the day is 2027-01-22 | accepted, for the version after 0.1.10; amends D-183; UNIT | 2026-12-23 |
| [D-333](#d-333) | IO-1 asks for `amd_iommu=force_isolation`, which keeps cards in AMD PCs from sending ready-made addresses past the IOMMU; `pci=noats` stays off the line, because some Intel graphics need what it switches off | accepted, for the version after 0.1.10; UNIT, VIRTUAL | 2026-12-23 |
| [D-335](#d-335) | TGOS's initrd counts the system's local settings that differ from the ones the version came with, and measures the numbers into PCR 11, without a name or a content; check K-14 shows them, not counted (`TGOS-MB-5`) | accepted for the version after 0.1.10; UNIT, and VIRTUAL for whole starts (E-652) | 2026-12-23 |
| [D-350](#d-350) | A proof can be tied to one player's TLS connection, account and question, in a field and under a label of its own; one TPM carries one account at a time. A clean PC whose administrator helps during the whole match stays possible, and we say so | accepted, for the version after 0.1.10; UNIT, no game uses it | 2026-12-23 |
| [D-355](#d-355) | A PC counts as a virtual machine by its own signs too, not only by systemd's word, and a real security chip in a virtual machine no longer gives `met` |
| [D-356](#d-356) | No virtual machine is disguised in the lab; to test a machine that systemd does not report, the test changes systemd's answer |
| [D-360](#d-360) | No key for tested versions stays on GitHub or on a PC: they are signed by hand from a USB stick, and the developer builds have a key of their own | accepted for the version after 0.1.10, changes [D-012](#d-012); UNIT, VIRTUAL with test keys; the real keys are unchanged so far | 2026-12-23 |
| [D-361](#d-361) | With one USB stick, the safe copy of the keys for updates is a closed file in a cloud drive. Two sticks stay the better way | accepted, for the version after 0.1.10; UNIT with test keys | 2026-12-23 |
| [D-370](#d-370) | An attack of the security suite counts only when it was refused for its own reason; anything else is "not tested" and holds a release. The judge names the build by its image and digest | accepted, for the version after 0.1.10; UNIT, the suite also VIRTUAL | 2026-12-23 |
| [D-376](#d-376) | Going back, and making the running version the next start, do what the person approved: the very entry, the loaded copy that goes, and no place in the boot menu from before the password | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-377](#d-377) | A version that was only offered stands apart in the list of skipped versions, because released programs skip everything under `entries` | accepted, for the version after 0.1.10; UNIT, with the released programs | 2026-12-23 |
| [D-373](#d-373) | One check at a time writes the status, a check from before a sleep is old, and a unit of its own starts the check after a sleep | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-374](#d-374) | The attestation with the later quote stays, and with a verifier configured only its results are saved | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-375](#d-375) | A password for each change of the mode, for the mode that the question names; an attestation is tried at once or not at all | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-290](#d-290) | The left Ctrl, the left Alt and Delete, held for five seconds, restart a PC whose screen is dead: the kernel's own key combination, switched on by TGOS | accepted, for the version after 0.1.10; VIRTUAL | 2026-12-23 |
| [D-291](#d-291) | TGOS tells the player that the graphics card stopped answering: during the game, as the reason when the game closes, and at the next login; by the kernel's log alone | accepted, for the version after 0.1.10; UNIT, VIRTUAL with written lines | 2026-12-23 |
| [D-292](#d-292) | TGOS restarts nothing by itself after a hang of the graphics card, ends no program for it, and changes no setting of the drivers | accepted, for the version after 0.1.10 | 2026-12-23 |
| [D-378](#d-378) | A name that TGOS did not write stands in quotation marks, unless TGOS's list has it as the title of that app; a message at the login names nobody's program; what is "my" crash is decided by the account | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |
| [D-379](#d-379) | What should happen where no document said it: no new approval while the verifier is away, notices fit for a stranger's eyes, hardware that nobody tried does not hold a release | accepted, for the version after 0.1.10; UNIT | 2026-12-23 |

## Records

### D-001

**VM platform: WSL2 + QEMU/KVM + OVMF (Secure Boot) + swtpm** *(approved 2026-12-01)*

> - **Status:** partly superseded by [D-010](#d-010): the lab no longer runs in WSL2 on Windows. QEMU/KVM, OVMF with
>   Secure Boot and swtpm are still the lab's VM platform.
> - **Decided:** 2026-12-01 (in the heading).
> - **Related:** E-001 to E-004 (WSL2 and nested KVM set up), E-010 (quirks of the lab tools), E-026 (the WSL lab moved
>   to the SSD), E-066 (the lab moved into a container on the TGOS PC).

- **Why:** only route on Windows 11 Home that gives a vTPM 2.0 with an EK certificate (swtpm_setup), OVMF builds
  with Secure Boot and distribution/Microsoft keys, measured boot into the vTPM, qcow2 snapshots/rollback, and a
  Linux-native toolchain (podman/bootc for image builds, tpm2-tools) in one place.
- **Rejected:** Hyper-V (not available on Home); VirtualBox 7.2.14 (VBoxSDS disabled; slower on top of Hyper-V;
  vTPM EK-certificate support unclear; would still need a Linux build VM); QEMU for Windows (no swtpm backend on
  Windows → no vTPM); VMware Workstation (account-gated download).
- **Host impact:** WSL package install + a new WSL distro on D:. No boot configuration, partition, firmware or
  security-setting changes (VirtualMachinePlatform/HypervisorPlatform were already enabled).

### D-002

**Base distribution: Bazzite (Universal Blue), as a bootc-derived image pinned by digest**

> - **Status:** accepted; corrected in place on 2026-12-08.
> - **Decided:** the record gives no date: 2026-12-01 or 2026-12-02. [R8](../research/R8-distro-evaluation.md)
>   recommended Bazzite on 2026-12-01, and the lab inspected its kernel that day (E-013). On 2026-12-02 an SELinux
>   policy was built from the Bazzite 45.20261125 base ([evidence](../evidence/M4/selinux-lock-rejected.txt), line 2).
> - **Related:** E-013, E-027 (NVIDIA modules signed with the Universal Blue key), E-048 (stock Bazzite refuses an
>   unsigned module), E-060 (the newer Bazzite base); [D-019](#d-019), [D-022](#d-022).

- **Evidence:** [R8](../research/R8-distro-evaluation.md) ranking + lab inspection of `ghcr.io/ublue-os/bazzite:stable`
  45.20261125 (digest `sha256:b0c3d992…`): kernel `7.3.5-ogc3.1.fc45` and all out-of-tree modules (xone, openrazer,
  v4l2loopback, nct6687d, …) signed by **Universal Blue** (`spki d4a2d02f…`, same key as `/etc/pki/akmods/certs/akmods-ublue.der`,
  valid to 2124) — on Epic's well-known list; Fedora shim 16.1 + GRUB 2.12 (Microsoft → Fedora CA chain); bootc 1.17 /
  ostree 2026.4 with composefs, read-only sysroot, rollback; cosign-signed images; NVIDIA variant ships ublue-signed modules.
- **Why not stock Fedora:** NVIDIA needs RPM Fusion akmods signed with a *local* MOK (not well-known; RPM Fusion
  declined pre-signed modules). **Why not Ubuntu 26.04 (contingency):** no `bpf` in `CONFIG_LSM`, less gaming polish,
  no image-based atomic updates by default. **openSUSE:** IOMMU passthrough by default. **Nobara/CachyOS:** EAC CAs not on Epic's public list.
- **Known gap closed by TGOS:** Bazzite's OGC kernel has *no* lockdown-on-Secure-Boot (`CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT`
  absent, `LOCK_DOWN_KERNEL_FORCE_NONE`, `MODULE_SIG_FORCE` unset) → stock Bazzite with SB on runs lockdown `none` and allows kexec.
  `SECURITY_LOCKDOWN_LSM_EARLY=y`, so explicit `lockdown=integrity` works.
  *Corrected on 2026-12-08:* this entry also said that it accepts unsigned modules. It does not while Secure Boot is on: IMA's architecture
  policy (`CONFIG_IMA_ARCH_POLICY=y`) switches signature enforcement on, and the same kernel refuses an unsigned module in TGOS's General
  mode ([probe](../evidence/M6/tgos-dev-0.1.2/N-08b/enforcement-probe.json)). The measured command line does not show this, so TGOS
  still sets `module.sig_enforce=1`. Stock Bazzite itself was probed later and refuses the unsigned module as well (E-048).

### D-003

**Protected Gaming Mode is the default boot; "General (developer) mode" is the extra entry**

> - **Status:** accepted; corrected in place on 2026-12-08.
> - **Decided:** the record gives no date: between 2026-12-01, when a protected entry first booted on Fedora (E-012,
>   E-014), and 2026-12-03, when the TGOS image booted protected by default (E-028).
> - **Related:** E-012, E-014, E-028, E-039 and E-042 (General entries only for TGOS deployments); [D-019](#d-019),
>   [D-021](#d-021).

- Protected kernel parameters ship in the image via `/usr/lib/bootc/kargs.d/` → bootc itself keeps them on the default
  deployment across updates (the robust path). A TGOS service generates a **General** GRUB entry in `/boot/grub2/custom.cfg`
  (sourced by bootupd's static `41_custom.cfg`) = same deployment minus protected parameters, `tgos.mode=general`.
- Rationale: Epic's post — "the more distributions that meet these requirements by default, the fewer players will need
  to change their setup". Users who need kexec, kernel debugging or direct hardware access pick General explicitly; that boot is
  measured differently (PCR 8), so it can never be mistaken for a protected boot. (*Corrected on 2026-12-08:* General mode does not help with
  unsigned modules. Own or DKMS modules need an enrolled key in both modes, and SB-3 fails in both while that key is enrolled.)
- Validated mechanism on classic Fedora first (E-012/E-014); bootc variant validated in M5.

### D-004

**Attestation: purpose-built independent verifier, not Keylime**

> - **Status:** accepted; corrected in place on 2026-12-08.
> - **Decided:** the record gives no date. The verifier core was first tested against TPM output on 2026-12-01 (E-008,
>   E-009, E-011).
> - **Related:** E-008, E-009, E-011, E-019 (relying-party challenge), E-033 (protocol hardening), E-057 (remote
>   attestation of 0.1.7, VIRTUAL), E-064 and E-067 (a physical TPM, with the verifier on the same PC, PHYSICAL);
>   [D-023](#d-023).

- Pure-Python verifier (no tpm2-tools on the verifier side) so vendors can audit it (about 1.5 kLoC when this was decided, 7,600 lines with comments in 0.1.2): TPM structures, quote, MakeCredential,
  EK chain, TCG log replay with data↔digest binding, policy. Keylime remains the reference for fleet use ([R9](../research/R9-attestation-prior-art.md)).
- Two round trips per attestation and no separate enrolment (corrected on 2026-12-08: this said "one round trip after enrolment";
  `src/tgos/evidence.py`). The quote nonce = SHA-256("tgos-attest-v1"‖session‖ActivateCredential secret‖optional relying-party
  challenge, since E-019), so one quote proves freshness **and** AK residency in the certified TPM. Results are Ed25519-signed and
  always carry a disclaimer that this is a development verifier and not an anti-cheat vendor's decision; virtual TPMs can only
  yield `met_on_virtual_tpm`.

### D-005

**Physical TPM trust store = Microsoft's signed TrustedTpm package; lenient anchors, strict paths**

> - **Status:** accepted; amended in place on 2026-12-08 (round 4, E-042, changed the rule for non-strict
>   intermediates); extended by [D-042](#d-042) on 2026-12-15 (what an EK leaf and an intermediate must be).
> - **Decided:** 2026-12-02 (E-016, E-017).
> - **Related:** E-015 (the EK chain of the development PC's Intel PTT, read from Windows, PHYSICAL), E-016, E-017,
>   E-042.

- `data/tpm-roots` imported by `tools/tpm_roots.py` from Microsoft's Authenticode-signed `TrustedTpm.cab` (52 roots /
  341 intermediates, 9 vendors incl. AMD fTPM, which R9 could not source elsewhere). Hash-pinned; provenance in `index.json`.
- Real TPM PKI violates strict DER (E-016). Policy: non-strict certificates may be **anchors** (trusted by pinning: only
  subject, key, validity used) but never intermediates; extension fields of leaf certificates may be read from the signed
  TBS bytes when strict parsing fails, with a warning surfaced in the result. Every signature is verified over original bytes.
  (Corrected on 2026-12-08: "never intermediates" ended with round 4, E-042. A non-strict intermediate is now used if `index.json`
  pins its hash and its signature verifies with a trust anchor; that holds for all seven in the package. Certificates from the TPM
  are still never read leniently.)
- TPM-stored EK chains (TCG indices 0x01C00100+) are accepted as *untrusted path material* (`ek_chain`, ≤16 certs).

### D-006

**ptrace_scope=1 in Protected Gaming Mode; handhelds are not a protected-by-default target yet**

> - **Status:** accepted. Whether TGOS's own hardening should count in the verdict is still open
>   ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)); today it does not ([D-017](#d-017)).
> - **Decided:** the record gives no date: 2026-12-02 or 2026-12-03. The security suite of 2026-12-02 was written while
>   the prototype still measured scope 2 (E-021, E-038). Scope 2 was tested with Wine on 2026-12-02
>   ([log](../evidence/M7/compat/ptrace-scope-wine-xproc-ab.txt)), and the image was rebuilt with `ptrace_scope=1` on
>   2026-12-03 (E-025).
> - **Related:** E-014, E-021, E-025, E-038, E-058; [performance.md](performance.md) F1;
>   [threat-model.md](threat-model.md) R12.

- `ptrace_scope=2` would very likely break Proton (wineserver needs `PR_SET_PTRACER` exceptions, honoured only at scope ≤1:
  research R6/R7, flagged by docs + synthesis). Protected mode measures `sysctl.kernel.yama.ptrace_scope=1`; K-9 warns only
  at 0. Game-memory protection is the anti-cheat's own BPF LSM program (EAC-8). Raise to 2 only after Wine/Proton is
  tested under it. (*Tested since:* scope 2 breaks Wine's access to its own processes, [performance.md](performance.md) F1, so it stays at 1.)
- Bazzite's OGC kernel dropped `lockdown` from CONFIG_LSM on 2026-08-03 so `ryzenadj` TDP control keeps working on handhelds,
  and `ujust check-anticheat` tells handheld users to hold off on lockdown (fact-checked, R1). EAC v2 still requires
  lockdown (IOMMU is exempt for handhelds). So the protected-by-default image targets desktops; a handheld variant needs
  TDP control through lockdown-compatible interfaces first. Known blocker, not hidden.

### D-007

**Seal the pre-OS measurements with IMA's boot_aggregate; identify the boot path by reference digests**

> - **Status:** accepted; extended in place by round 3 (E-034) and round 4 (E-042, written in on 2026-12-08).
> - **Decided:** 2026-12-02 (E-020 names it as the design of the round-2 fixes).
> - **Related:** E-018 (the append attack), E-020, E-023, E-034, E-036, E-042; [D-019](#d-019).

- Replay binds the *digest sequence per PCR*, not *when* an event was extended, and the TPM never binds event types, PCR
  labels or event data that is not hashed. Root can extend PCRs 0-15 after boot. First-occurrence rules (E-018) only help
  when a genuine event exists; on boots whose PCR 8 is genuinely empty (UKI/systemd-boot) a single appended event wins
  (review eventlog-1/policy-2, critical). Fix: quote PCR 10, replay the IMA log (template digests recomputed from template
  data), and require IMA's first entry `boot_aggregate` = H(PCR 0..9 at kernel init, before userspace) to equal
  H(replayed TCG PCR 0..9). Any post-boot extension of PCR 0-9 then fails, however events are relabelled or ordered.
- Device paths and labels are attacker-editable; only digests count. The first PCR 4 application must be a
  Microsoft-signed shim on an Authenticode-digest allowlist (`data/reference/`), and a well-known `db` authority must exist.
- Kernel command lines are interpreted with the kernel's own `next_arg()` semantics (and, since 0.1.8, for the words that user
  space applies, also with the rules of systemd, dracut and kmod: [D-040](#d-040)), exact sysctl names, allowlisted IOMMU
  tokens, and protected boots must have a "clean" command line (review policy-1/3/4/6).
- Round 3 (E-034): IMA can be kept from extending PCR 10 (kdump-mode `ima=off`, `initcall_blacklist=security_initcall_late`
  on 7.x or `init_ima` on older kernels, TPM-bypass), so the boot path may not rely on the seal. TGOS accepts exactly
  shim → allowlisted GRUB build → one kernel, judged on PCR 4 order. GRUB is pinned by Authenticode digest
  (`data/reference/grub-allowlist.json`) because Fedora also signs `grubx64-cc.efi`, which measures nothing into PCR 8.
  The firmware `db` authority must precede shim's SbatLevel in PCR 7, MokList/MokListX must be in PCR 14, and the
  measured line may not disable or weaken IMA. `lab/image-build.sh` refuses an image whose shim or GRUB is not on the
  allowlists ([0.1.3 check](../evidence/M4/0.1.3/desktop/boot-path-refcheck.txt)).
- Round 4 (E-042; added on 2026-12-08): MokManager may run between shim and GRUB, if its digest is listed with that shim build.

### D-008

**Epic's Linux path: official launcher and service, no TGOS kernel-parameter change (2026-12-03)**

> - **Status:** accepted.
> - **Decided:** 2026-12-03 (in the heading).
> - **Related:** E-024, E-031 (Epic's EAC service installed on TGOS, VIRTUAL), E-065 (the first games with an
>   anti-cheat, PHYSICAL), E-068 (what Epic's launcher checks, VIRTUAL).

- Fortnite went live on Linux on 2026-12-02: the Windows build under Proton, from the Epic Games Launcher, protected by
  EAC v2 (eBPF + a system service, no kernel module). Epic lists Bazzite among the tested distributions. Its player guide
  gives Bazzite four parameters: `lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1`
  (evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md). Protected Gaming Mode already measures all four, so TGOS
  changes nothing in its parameters.
- TGOS never redistributes Epic's binaries. `ujust install-epic-games-launcher` downloads Epic's official AppImage on the
  user's request (Fedora-family systems are supported with the AppImage). `ujust install-eac-helper` runs Epic's
  documented `easyanticheat_eos_setup install standalone`, and only Flatpak launchers need it. Both ship in image 0.1.1.
- Bazzite already ships `ujust check-anticheat` (a runtime readiness check). TGOS keeps it as an independent second
  opinion next to its measured `tgos status`.

### D-009

**The verdict counts Epic's list, measured command-line integrity and runtime enforcement (2026-12-04)**

> - **Status:** accepted; amended by [D-040](#d-040) on 2026-12-15 (what K-6 reads, not what the verdict counts).
> - **Decided:** 2026-12-04 (in the heading); drafted on 2026-12-03 as "D-008" in the round-4 brief.
> - **Related:** E-036 (the round-3 review that found the bypass), E-042, E-043, E-044, E-045, E-058; [D-017](#d-017),
>   [D-023](#d-023), [D-024](#d-024).

- **Decision.** `eac_linux_v2_platform_requirements` is met only if all of these pass:
  - TGOS's 12 checks for Epic's eight published requirements (corrected on 2026-12-08: this said "Epic's 12 published checks"): TPM-1, MB-1, MB-2, SB-1..3, K-1..5, IO-1;
  - **K-6:** no integrity-weakening or boot-control parameter on the measured kernel command line (judged as the kernel,
    systemd, dracut and kmod read it since 0.1.8, [D-040](#d-040));
  - **PM-2:** Protected Gaming Mode's runtime enforcement is in force. This applies only on TGOS protected boots
    (measured `tgos.mode=protected`); elsewhere it is n/a.

  UNKNOWN or missing in any of these means `not_met`. The list lives in `tgos.policy.checks.VERDICT_CHECKS`, and the
  dashboard imports it. Round 4 first drafted this as "D-008"
  ([brief](../evidence/fixes/round4/lead-brief.md)).
- **Why.** The round-3 review showed root could add `init=/bin/sh`, a kernel debugger,
  `efi=no_disable_early_pci_dma` or `systemd.mask=tgos-protected-hardening.service` to the protected entry and still
  get `met_on_virtual_tpm` (bypass F1, image IMG-1). A masked hardening unit also went unnoticed. Epic's requirements
  presuppose that the measured boot is the one whose properties are reported.
- **Consequences:**
  - honest but weakening parameters now fail the verdict (`mitigations=off`, `nokaslr`, ...);
  - four K-6 entries are reported but not counted, each for a stated reason: `vfio_pci.ids` (IO-1 judges the IOMMU),
    `ima_appraise=` (ignored under Secure Boot), `selinux=0` and `enforcing=0` (K-7 reports SELinux). Values of `lockdown=`,
    `module.sig_enforce=` and the kexec sysctl that have no effect are reported the same way; K-2, K-3 and K-4 judge those;
  - remote PM-2 facts are attester-reported, so they can only add failures; an attester that reports nothing gets
    n/a, and a remote verifier never sees an `/etc` mask;
  - removing `tgos.mode=protected` makes PM-2 n/a, so the boot is judged like any distribution: Epic's 12 + K-6.
- *Amended on 2026-12-15 by [D-106](#d-106) (E-211):* the verdict also counts K-10, the kernel and the initrd of a published
  TGOS release, on TGOS protected boots only (n/a elsewhere, like PM-2).
- *Amended on 2026-12-23 by [D-330](#d-330) (E-640):* without `tgos.mode=protected` K-10 is unknown, not n/a, so such a boot is not
  `met`, on any system.

### D-010

**The lab runs in one container on the TGOS PC, not in WSL**

- **Status:** accepted. Partly supersedes [D-001](#d-001): the WSL2 part. QEMU/KVM, OVMF with Secure Boot and swtpm are
  still the lab's VM platform.
- **Decided:** 2026-12-11 (E-066).
- **Context:** Until 0.1.7 the lab ran in WSL2 on the development PC's Windows (D-001). Then the project moved to the
  same PC running TGOS 0.1.7 (DEVELOPMENT.md section 5a). TGOS's `/usr` is read-only, and people use the PC every day.
- **Decision:** everything that `lab/*.sh` needs runs in one rootful podman container with systemd and Fedora 45
  (`lab/host-container.sh`, [Containerfile](../lab/host-container/Containerfile)). Nothing is installed on the PC. The
  container gets the KVM, tun, fuse and loop devices only, not the disks or the TPM; a private network behind NAT; a
  read-only `/sys`; and by default at most 70 % of the PC's memory. (*Later, [D-281](#d-281):* 7 GiB, or 70 % when that is less.) It needs root (`sudo lab/host-container.sh ...`).
  The PC stays in Protected Gaming Mode while the lab runs.
- **Rejected alternatives and why:** installing the lab's tools on the PC: its `/usr` is read-only and it is in daily
  use ([lab record](../evidence/fixes/real-pc/lab/README.md)). The WSL lab: the PC runs TGOS now (E-066).
- **Consequences:** the limits guard against a mistake in a test script, not against hostile software: root in the
  container has every capability, and the kernel is the PC's own. The container cannot open the PC's disks, Windows'
  partition, TPM, memory or NVRAM ([limits](../evidence/fixes/real-pc/lab/limits.txt)). 0.1.7, built there from its tag,
  has the release's image id. The lab's disk: [D-011](#d-011).
- **Evidence:** E-066; [lab record](../evidence/fixes/real-pc/lab/README.md);
  [lab/host-container.sh](../lab/host-container.sh) (header).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-066 and section 5a ("Lab"); evidence/fixes/real-pc/lab/README.md;
  lab/host-container.sh lines 1-19.

### D-011

**The lab's disk files take all their space at once; never a sparse file on NTFS**

- **Status:** accepted.
- **Decided:** 2026-12-11, after the first lab disk on the TGOS PC failed.
- **Context:** The PC's SSD is too small for the lab. The lab's data lies in one file on the PC's hard disk, with a
  write cache (dm-writecache) in a second file on the SSD (`lab/host-container/slow-disk.sh`). The first image file was
  a sparse file on the hard disk's NTFS file system. After 3.5 hours it lay in 230,000 pieces. NTFS allows 256 KB for
  the list of a file's pieces; this list had 712 KB, and the kernel's NTFS driver gave up, later even for reading.
  Nothing was lost.
- **Decision:** both files take all their space when they are made (`create` uses `fallocate`), and `up` refuses a
  sparse image. On NTFS the driver only tells where the image lies; then the script unmounts that disk, and the lab
  works on those places of the partition through the device mapper. Three settings make the hard disk usable: the cache
  keeps emptying itself under load, the disk queue is deeper, and programs that ask for a flush after every small file
  no longer wait for it (the device is set to `write through`).
- **Rejected alternatives and why:** a sparse file on NTFS: the failure above. Waiting for each flush: 4 MB/s instead of
  44 MB/s while `bootc` filled a disk image.
- **Consequences:** while the lab is up, nothing can mount that disk. A power failure can cost the last writes and in
  the worst case the lab's file system, so the lab keeps nothing that cannot be made again. The two files belong
  together: the image is never mounted alone. (Earlier, in WSL, the lab had moved from the hard disk to the SSD for
  speed: E-026.)
- **Evidence:** [lab record](../evidence/fixes/real-pc/lab/README.md), "What went wrong on the way";
  [slow-disk.sh](../lab/host-container/slow-disk.sh).
- Written down on 2026-12-14 from: evidence/fixes/real-pc/lab/README.md (table "What went wrong on the way");
  lab/host-container/slow-disk.sh lines 1-20, 34 and 58-64; DEVELOPMENT.md E-026 and section 5a ("Lab").

### D-012

**Updates come from GitHub's registry, signed with TGOS's own two update keys**

- **Status:** accepted. *Changed on 2026-12-23 by [D-360](#d-360), for the version after 0.1.10:* the developer builds get a key of their own, and tested versions are signed off GitHub.
- **Decided:** 2026-12-08: updates from GitHub were decided on that day (DEVELOPMENT.md section 5,
  "Updates from GitHub"). The design below came from the reviews of 2026-12-08 and 2026-12-09 and was built into 0.1.6
  (E-054).
- **Context:** The brief asks for reliable and secure operating system updates ([project-brief.md](project-brief.md)).
  Updates from GitHub were built into 0.1.6. Before that, updates were shown only with the lab's own registry and a lab
  key (E-037), and a system with 0.1.5 has neither TGOS's update rule nor its keys ([threat-model.md](threat-model.md)
  §4.6).
- **Decision:**
  - An installed system follows the tag `stable` of the project's packages on GitHub's registry (`tgos`, and
    `tgos-nvidia` for the NVIDIA image). The installer writes this source; the addresses are in
    [data/update-source.json](../data/update-source.json).
  - One `sigstoreSigned` rule with `matchRepository` covers the project's whole namespace, with two keys: a main key and
    a spare ([update-source.py](../image/build/update-source.py), `rules_for`). `tgos-update-rule.service` puts it back
    at every start.
  - GitHub rebuilds each tagged version and signs it only if its digest equals the one that passed the lab's release
    test (`release/tested-images.json`). The signing job runs nothing from the image
    ([image.yml](../.github/workflows/image.yml), header).
  - `stable` moves only in a manual run with a version, forwards or back, after a check that reads the images without a
    login, as a PC does.
  - Developer builds are published untested in packages of their own, `tgos-dev` and `tgos-nvidia-dev`, signed with the
    same key ([D-013](#d-013)).
- **Rejected alternatives and why:**
  - A rule for two exact names: Bazzite's `ujust toggle-nvk` derives the name `tgos-nvidia-open`, which then fell to
    "accept anything" (review GH-4).
  - `stable` moved by any run on a tag: any run on an old tag moved it, and going back on purpose was not prepared
    (UY-2).
  - The check "like a PC" while logged in: private packages looked published (PC-6, UY-4).
  - A separate key for developer builds: it needs that key in every image, and it was left out so that a PC with 0.1.6
    can follow the developer builds ([threat-model.md](threat-model.md) §4.6). `matchRepository` and the workflow keep
    developer builds away from `stable`; a changed workflow is stopped only by review.
  - Signing with a key that the previous version did not ship: no PC would accept it (image.yml, header).
- **Consequences:** the update keys sign update images only; the boot chain is unchanged (D-002). The GitHub account
  must never be renamed or deleted, because its name is in the origin of every installed system
  ([data/update-source.json](../data/update-source.json)). The first change from 0.1.5 to the published address is
  protected by HTTPS only. An older signed version is accepted ([D-028](#d-028)). Where the private keys are kept is an
  open item ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)). Shown: a real update from GitHub's registry
  and a new version found by the daily update, VIRTUAL (E-056, E-059); on the real PC the daily update, started by its
  timer, asked `stable` and found nothing newer, PHYSICAL (E-069). No real PC has changed version yet.
- **Evidence:** E-054 to E-059, E-069; [reviews of the update path](../evidence/fixes/updates/review-0.1.6.md);
  [threat-model.md](threat-model.md) §4.6.
- Written down on 2026-12-14 from: DEVELOPMENT.md section 5 ("Updates from GitHub"), section 5a, E-037, E-054 to E-059,
  E-069; evidence/fixes/updates/review-0.1.6.md (PC-1, PC-6, UY-2, UY-4, UY-5, GH-2, GH-4); .github/workflows/image.yml
  lines 1-28; data/update-source.json; image/build/update-source.py lines 45-46; docs/threat-model.md §4.6.

### D-013

**Image changes land on `dev` first; `main` gets released versions**

- **Status:** accepted.
- **Decided:** 2026-12-09, with the developer branch (E-054; [threat-model.md](threat-model.md) §4.6 dates the branch).
- **Context:** Since 0.1.6 installed PCs follow `stable` on GitHub's registry ([D-012](#d-012)).
- **Decision:** every change of the image lands on `dev` first. Every push to `dev` builds both images on GitHub and
  publishes them signed and untested as `tgos-dev:latest` and `tgos-nvidia-dev:latest`; only a PC whose owner chose them
  follows them (`ujust tgos-updates dev`). `main` gets what passed a release run in the lab, and a tag `vX.Y.Z`, which
  starts the signing of the tested digests. Documents and evidence about a released version go to `main`. DEVELOPMENT.md
  section 5a says "directly"; since 2026-12-11 such changes reached `main` through pull requests (#1 to #3 in the
  history of `main`), and [CONTRIBUTING.md](../CONTRIBUTING.md) asks for that.
- **Rejected alternatives and why:** none recorded.
- **Consequences:** each push to `dev` costs about 45 minutes of GitHub's machines and reaches at once everybody who
  follows the developer builds. A push to `dev` runs `.github/scripts/dev.sh` from the pushed commit with the signing
  key, so a stolen push token is a stolen update key (DEVELOPMENT.md section 6; the open item about a GitHub
  environment, [roadmap.md](roadmap.md#what-has-to-be-done-by-hand)). Bringing `dev` up to `main` is a housekeeping item
  before the next push to `dev` ([roadmap.md](roadmap.md#housekeeping)).
- **Evidence:** E-054; [image.yml](../.github/workflows/image.yml), header; [threat-model.md](threat-model.md) §4.6.
- Written down on 2026-12-14 from: DEVELOPMENT.md section 5a ("Developer branch `dev`") and section 6 ("The signing key
  on GitHub"), E-054; .github/workflows/image.yml lines 1-14; `git log` of `main` (merges #1 to #3, 2026-12-11 and
  2026-12-14); CONTRIBUTING.md ("Branches").

### D-014

**The image's label carries TGOS's release date; its own date field stays the Bazzite base's**

- **Status:** accepted.
- **Decided:** the label on 2026-12-08 (first review of the update path, PC-3 and UY-3; built into 0.1.6). The base's
  date in the image's own date field on 2026-12-10 (E-055 c).
- **Context:** An image has a label `org.opencontainers.image.created` and a date field of its own (`created`). The
  build sets the date field from `SOURCE_DATE_EPOCH`, taken from the base image's date, so that the build is
  reproducible ([lab/image-build.sh](../lab/image-build.sh), lines 73-85). Bazzite's updater warns every day once the
  running image is older than a month ([image/Containerfile](../image/Containerfile), lines 38-39). rpm-ostree, which
  Bazzite's updater uses on a PC with local rpm-ostree changes, refuses an image with an older date ("chronologically
  older") unless it is given `--allow-downgrade` (E-055 c).
- **Decision:** the label carries TGOS's release date (`TGOS_RELEASED`). The image's own date field stays the date of
  its Bazzite base, on purpose.
- **Rejected alternatives and why:** no date of TGOS's own: every PC would warn daily that there has been no update for
  over a month (PC-3). TGOS's release date in the date field: a PC with local rpm-ostree changes could then never follow
  a version that is taken back without `--allow-downgrade`; with the base's date it follows within one base.
- **Consequences:** Bazzite's updater app shows the base's date as "Last Update" and calls the image "bazzite:stable";
  the name belongs to the open item about Fedora's and Bazzite's names. Across a change of the Bazzite base,
  such a PC still needs `sudo rpm-ostree upgrade --allow-downgrade`, or the boot menu and `ujust tgos-updates hold`.
  Shown in a container with the real bootc, ostree and rpm-ostree and test images, not on a PC (E-055).
- **Evidence:** [taken-back record](../evidence/fixes/updates/taken-back/README.md); E-055; [review
  record](../evidence/fixes/updates/review-0.1.6.md) (PC-3).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-055 and section 5a ("Not changed in 0.1.7, on purpose");
  image/Containerfile lines 38-39 and 65; lab/image-build.sh lines 73-85; evidence/fixes/updates/taken-back/README.md
  lines 22-24; evidence/fixes/updates/review-0.1.6.md (PC-3, UY-3).

### D-015

**The IOMMU domain-type lock drops `CAP_SYS_RAWIO`; no SELinux lock**

- **Status:** accepted.
- **Decided:** 2026-12-02 (E-022).
- **Context:** Root can give an IOMMU group whose devices have no driver an `identity` (passthrough) domain by writing
  `/sys/kernel/iommu_groups/<n>/type`. DMA from that device then bypasses translation, which undoes the measured
  `iommu.passthrough=0`. The kernel checks `CAP_SYS_ADMIN` and `CAP_SYS_RAWIO` for this write, not lockdown.
- **Decision:** on protected boots `tgos-protected-hardening.service` removes `CAP_SYS_RAWIO` from PID 1's capability
  bounding set and from the usermode-helper set, early in the boot. No process started afterwards, root included, gets
  it back until the next boot ([image/README.md](../image/README.md#iommu-domain-type-lock-mechanism-proof-and-limits)).
- **Rejected alternatives and why:** the first design, an SELinux module that labels `/sys/kernel/iommu_groups`, with
  `secure_mode_policyload`. SELinux enforces nothing for permissive domains, the Bazzite/Fedora policy has 31 of them,
  and `unconfined_t` may transition into any domain, so root could step around the lock. It also froze every SELinux
  boolean change for the boot ([analysis](../evidence/M4/selinux-lock-rejected.txt)). TGOS no longer changes the SELinux
  policy at all.
- **Consequences:** in Protected Gaming Mode raw ATA/SCSI commands (SMART of SATA disks, `hdparm`), MSR reads
  (`turbostat`) and `FIBMAP` are lost, and a program with a forced `cap_sys_rawio` file capability cannot start, even
  for root (E-040). Root cannot open `/proc/kcore` in Protected Gaming Mode (VIRTUAL, E-047; on 0.1.7:
  [log](../evidence/M7/proton-tgos-0.1.7/protected.txt)). A mask of the unit is reported locally by PM-2 and, when it is
  on the measured line, by K-6; a remote verifier cannot see an `/etc` mask ([threat-model.md](threat-model.md) R2,
  [PARTIAL]). A lockdown gate for this write in the kernel is one of the upstream proposals of roadmap task 8. *(Since 2026-12-15, [D-056](#d-056): the SATA disks' health is read once at each start, before the drop.)*
- **Evidence:** E-022; [experiment](../evidence/M4/iommu-lock-experiment-fc45.txt) (VIRTUAL, Fedora 45 VM); test N-11 of
  the security suite in every release run; [protected-gaming-mode.md](protected-gaming-mode.md) §2.
- Written down on 2026-12-14 from: DEVELOPMENT.md E-022, E-040, E-047; image/README.md lines 81-130;
  evidence/M4/selinux-lock-rejected.txt; docs/threat-model.md R2; docs/protected-gaming-mode.md §2; docs/roadmap.md task
  8.

### D-016

**On the development PC: no change to the TPM, and N-08a only right before a restart**

- **Status:** accepted.
- **Decided:** 2026-12-11, when the security suite's attacks were first run on the real PC (E-067).
- **Context:** The development PC is a private PC in everyday use. It runs TGOS next to Windows, Windows uses the same TPM, and
  games with anti-cheat are played on it ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 5). Test N-08a tries to load kernel modules that
  the kernel must refuse, to write to `/dev/mem` and to a CPU register, and to use kexec. The kernel enters the refused
  modules into its list of measured files (IMA, PCR 10) and into its log until the next restart, and every attestation
  until then sends that list.
- **Decision:** `lab/suite/physical.py` runs only the tests that need no restart. It loads keys into the TPM for a
  moment and signs quotes. It stores nothing in the TPM, clears nothing and tries no password, and it compares the TPM's
  lockout counter, stored keys and NV indices before and after. N-08a runs only when `--only` names it, as the last
  thing before a restart, with no game started in between.
- **Rejected alternatives and why:** N-08a together with the other tests: nobody knows what an anti-cheat makes of
  refused module names in the measured list.
- **Consequences:** N-08a has not run on physical hardware; [physical-validation.md](physical-validation.md) step 6
  lists it as still to be run. Only `summary.txt` and `summary.json` of a run are published; the `raw` folder holds the
  TPM's certificate ([D-032](#d-032)). On the real PC the 13 tests without a restart passed, and the TPM's lockout
  counter, stored keys and NV indices were as before (PHYSICAL, E-067).
- **Evidence:** E-067; [record](../evidence/physical/security-2026-12-11.md);
  [lab/suite/physical.py](../lab/suite/physical.py) (module docstring).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-067; lab/suite/physical.py lines 1-22;
  evidence/physical/security-2026-12-11.md lines 20-35; docs/physical-validation.md lines 110-125; CONTRIBUTING.md rule 5.

### D-017

**TGOS's own hardening is reported, not counted in the verdict**

- **Status:** accepted. Whether it should count is still to be decided
  ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)).
- **Decided:** 2026-12-04, on review finding DV-R01 in round 4b
  ([brief](../evidence/fixes/round4b/lead-brief.md), "Decisions"). It rests on D-006 and D-009.
- **Context:** Protected Gaming Mode measures hardening that Epic does not ask for: Yama's `ptrace_scope=1`,
  `kptr_restrict=1`, `dmesg_restrict=1`, `unprivileged_bpf_disabled=1` and `perf_event_paranoid=2`
  ([data/protected-kargs.conf](../data/protected-kargs.conf), TGOS-K-9). These sysctls and the LSMs Yama, SELinux,
  Landlock and IPE are reported, by K-9 among others (DEVELOPMENT.md section 6). A round-4 review finding (DV-R01, rated
  high) showed that a measured protected line that lowers these sysctls still gets `met`; its skeptic refuted it
  (severity nit).
- **Decision:** K-9 stays informational. A measured protected line that lowers TGOS's own sysctls is a truthful
  measurement: K-9 reports it, and game memory protection is the anti-cheat's BPF LSM job (EAC-8, judged by K-5). PM-2's
  sysctl part checks only that the running values are the measured ones, and its text says "as measured". PM-1, K-7,
  K-8, K-9, IO-2, CPU-1 and VIRT-1 do not count ([checks.py](../src/tgos/policy/checks.py), the comment above
  `EPIC_EAC_V2_CHECKS`).
- **Rejected alternatives and why:** counting them: `met` would then be stricter than Epic asks (DEVELOPMENT.md section
  6).
- **Consequences:** a measured protected line that drops Yama or lowers `ptrace_scope` stays `met`; K-9 shows a warning
  ([threat-model.md](threat-model.md) R4). The sweep on TGOS's real line lists every such word (E-058).
- **Evidence:** [round-4b brief](../evidence/fixes/round4b/lead-brief.md); E-058; [threat-model.md](threat-model.md) R4.
- Written down on 2026-12-14 from: evidence/fixes/round4b/lead-brief.md lines 27-33;
  evidence/fixes/round4/review-summary.md (DV-R01); data/protected-kargs.conf lines 21-29; DEVELOPMENT.md section 6
  ("Should TGOS's own hardening count in the verdict?"), E-058; src/tgos/policy/checks.py lines 1468-1478;
  docs/threat-model.md R4.

### D-018

**The vendor submission stays an unsent draft**

- **Status:** accepted. Whether to send it is still open ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)).
- **Decided:** not recorded. DEVELOPMENT.md milestone M8 says "not sent"; the current draft
  is dated 2026-12-11.
- **Context:** [vendor-submission.md](vendor-submission.md) is a technical submission to Epic's EAC Linux v2 team, with
  sections for other anti-cheat vendors, that links into this repository.
- **Decision:** it stays a draft for the maintainer to review and send. Nothing has been sent to any vendor. Two
  decisions come first: a licence for the repository, which has none, and whether to send.
- **Rejected alternatives and why:** none recorded.
- **Consequences:** no vendor has accepted or reviewed TGOS (the submission's header says so). TGOS's results come from
  its own development verifier and say that they are not an anti-cheat vendor's decision (D-004).
- **Evidence:** [vendor-submission.md](vendor-submission.md), header; [final-report.md](final-report.md), next steps.
- Written down on 2026-12-14 from: DEVELOPMENT.md section 5 (M8) and section 6 ("Vendor submission");
  docs/vendor-submission.md lines 6-7; docs/final-report.md line 282; README.md line 87.

### D-019

**The boot path is shim → GRUB → kernel with `kargs.d`, not a signed UKI**

- **Status:** accepted.
- **Decided:** 2026-12-01 (E-006).
- **Context:** Epic asks for protections that are explicitly enabled at boot time, so a verifier must find the kernel
  parameters in a measurement. E-006 found where each boot path measures the kernel command line. GRUB measures it into
  PCR 8 as a `kernel_cmdline:` event whose digest is the SHA-256 of the text, so the text is bound to the TPM. A UKI
  carries its command line inside the signed image and measures it into PCR 11.
- **Decision:** TGOS boots Fedora's shim, Fedora's GRUB and Bazzite's kernel. The protected parameters ship in
  `/usr/lib/bootc/kargs.d/`, bootc puts them on the boot entry, and GRUB measures them into PCR 8
  ([architecture.md](architecture.md) §3, D-003).
- **Rejected alternatives and why:** a signed UKI. Its command line cannot change without signing the UKI again, which
  needs a key of TGOS's own or distribution-signed add-ons (E-006); that key would have to be on Epic's list, and a UKI
  also makes systemd extend PCRs 0-7 ([research-report.md](research-report.md), "GRUB + kargs.d vs signed UKIs"). TGOS
  keeps no key of its own in the protected boot chain (TGOS-KEY-1 in [requirements-matrix.md](requirements-matrix.md),
  D-002).
- **Consequences:** the command line is measured, not signed (research-report.md). A verifier therefore judges the
  measured line: K-6 ([D-009](#d-009)) and the accepted boot path in PCR 4 order, which is exactly shim, a listed GRUB
  build and one kernel ([D-007](#d-007), round 3).
- **Evidence:** E-005, E-006; [architecture.md](architecture.md) §3; [research-report.md](research-report.md).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-005, E-006, D-007; docs/research-report.md lines 103 and 237;
  docs/architecture.md line 87; data/protected-kargs.conf lines 2-3.

### D-020

**Lockdown level `integrity`, not `confidentiality`**

- **Status:** accepted.
- **Decided:** the date is not recorded. The first protected boot, on 2026-12-01, already ran with lockdown
  `[integrity]` (E-014).
- **Context:** Kernel lockdown has two levels. Epic's requirement names integrity. Confidentiality also blocks
  `/proc/kcore`, kprobes, tracefs and `bpf_probe_read_kernel`.
- **Decision:** the protected entry measures `lockdown=integrity`
  ([data/protected-kargs.conf](../data/protected-kargs.conf)). K-3 passes only for integrity. A measured or running
  `confidentiality` gives UNKNOWN, and so `not_met` ([checks.py](../src/tgos/policy/checks.py), K-3).
- **Rejected alternatives and why:** confidentiality. It withdraws `bpf_probe_read_kernel`, which libbpf's
  `BPF_CORE_READ` uses, so many eBPF programs, possibly EAC's own, would fail to load
  ([research/R6](../research/R6-kernel-security.md); [protected-gaming-mode.md
  §1.1](protected-gaming-mode.md#11-why-integrity-not-confidentiality)). Epic's launcher's own check does not accept it
  either (E-068, VIRTUAL).
- **Consequences:** kprobes, tracefs and uprobes, `bpf_probe_read_kernel` and most of perf stay open to root. Closing
  them while a game runs is the job of the anti-cheat's own eBPF LSM program; a TGOS baseline policy is planned
  ([threat-model.md](threat-model.md) R5). `/proc/kcore` is closed by the IOMMU lock instead ([D-015](#d-015)).
- **Evidence:** E-014, E-068; [launcher record](../evidence/M7/eac/launcher-check/README.md).
- Written down on 2026-12-14 from: data/protected-kargs.conf lines 7-8; docs/protected-gaming-mode.md §1.1 and §2;
  research/R6-kernel-security.md lines 96-98 and 123; src/tgos/policy/checks.py lines 1026-1058;
  evidence/M7/eac/launcher-check/README.md lines 24 and 47; DEVELOPMENT.md E-014, E-068.

### D-021

**General-mode entries: a generated block, only for TGOS deployments, chosen for one boot**

- **Status:** accepted.
- **Decided:** 2026-12-01 (grubby rejected, E-012); 2026-12-03 (entries only for TGOS deployments: the L3 design in the
  [round-4 brief](../evidence/fixes/round4/lead-brief.md)); 2026-12-04 (no entries while the default deployment is known
  not to be TGOS: an extension, accepted in the [round-4b brief](../evidence/fixes/round4b/lead-brief.md)).
- **Context:** D-003 makes the protected entry the default, so the General entry is the extra one. On the Fedora
  prototype the first protected entry, made with `grubby --add-kernel`, did not boot: grubby strips `/boot` from the
  paths, assuming a separate `/boot` partition (E-012). After `bootc switch` to stock Bazzite, TGOS's shutdown unit
  wrote a General entry for Bazzite, and nothing maintained the block afterwards (L3, E-039).
- **Decision:** [bootentries.py](../src/tgos/bootentries.py) writes a marked block into `/boot/grub2/custom.cfg`, which
  bootupd's static `41_custom.cfg` sources. The block has one entry for each TGOS deployment (one whose root holds
  `usr/lib/bootc/kargs.d/10-tgos-protected.toml`), named `tgos-general-<n>` by the deployment's index, each inside `if [
  -f <its kernel> ]`. It is removed when no deployment is TGOS, and when the default deployment is known not to be TGOS.
  `tgos mode general` selects General for the next boot only, through GRUB's `next_entry`. Modes change only through a
  restart.
- **Rejected alternatives and why:** `grubby --add-kernel` (E-012; the prototype cloned the default BLS file instead).
  Entries for every deployment: stale entries for stock Bazzite (L3). Switching in place: kexec keeps the PCRs of the
  first boot, and protected mode disables kexec ([architecture.md
  §4.1](architecture.md#41-how-mode-switching-preserves-measured-boot-integrity)).
- **Consequences:** GRUB measures each `[ -f ]` test into PCR 8; the policy's PCR 8 grammar counts it neither as a
  kernel load nor as a command line (bootentries.py, module docstring). The block is written again at every boot and at
  shutdown; `tgos bootentries remove` deletes it by hand, and on a TGOS system the services write it again. General mode
  never meets Epic's requirements: K-3, K-4 and IO-1 fail there (VIRTUAL, E-028).
- **Evidence:** E-012, E-028, E-039, E-042; [leave test](../evidence/M5/leave-test-0.1.1.txt);
  [architecture.md](architecture.md) §4.1 and §4.2.
- Written down on 2026-12-14 from: DEVELOPMENT.md E-012, E-028, E-039, E-042; evidence/fixes/round4/lead-brief.md lines
  118-140; evidence/fixes/round4b/lead-brief.md lines 34-35; src/tgos/bootentries.py lines 1-56; docs/architecture.md
  lines 162-210.

### D-022

**The NVIDIA image is the same Containerfile on Bazzite's `nvidia-open` base**

- **Status:** accepted.
- **Decided:** 2026-12-03 (E-027); the image first booted on 2026-12-04 (E-041, VIRTUAL).
- **Context:** D-002 chose Bazzite partly because its NVIDIA variant ships kernel modules signed with the Universal Blue
  key, which is on Epic's list. E-027 checked Bazzite's `nvidia-open` base of the same release: the same kernel, and all
  38 out-of-tree modules, NVIDIA's included, signed with that key.
- **Decision:** TGOS's NVIDIA image is built from the same Containerfile on that base, pinned by digest
  (`lab/image-build.sh --base … --variant nvidia-open`), and published as `tgos-nvidia`. It has no ISO of its own: a PC
  is installed from the desktop ISO and changes with `ujust tgos-updates nvidia`.
- **Rejected alternatives and why:** an NVIDIA path with keys of TGOS's own: not needed (E-027, "NVIDIA path without new
  keys"), and TGOS keeps no key in the protected chain (D-002). The guide names `ujust tgos-updates nvidia`, not
  Bazzite's `ujust toggle-nvk`; that recipe asks for `tgos-nvidia-open` (review GH-4), a name under which TGOS publishes
  nothing.
- **Consequences:** no new keys. The NVIDIA image has never run with an NVIDIA card: in the lab the kernel accepted the
  driver's signature and the driver stopped with "No such device" (VIRTUAL, E-041, E-059). A physical test with an
  NVIDIA card is part of roadmap task 4.
- **Evidence:** E-027, E-041, E-059; [module signatures](../evidence/M4/nvidia-variant-module-signatures.txt);
  [physical-validation.md](physical-validation.md), equipment matrix.
- Written down on 2026-12-14 from: DEVELOPMENT.md E-027, E-041, E-059, D-002 and section 5a ("Published on 2026-12-10");
  docs/physical-validation.md line 21; docs/install-and-recovery.md line 381; evidence/fixes/updates/review-0.1.6.md
  (GH-4).

### D-023

**Facts that the attesting machine reports can only add failures**

- **Status:** accepted.
- **Decided:** 2026-12-02 (fixes FIX-5 and FIX-6 of the M6 suite, E-021); kept for PM-2 in round 4 (D-009).
- **Context:** In remote attestation some facts are not bound to the TPM quote: the IOMMU groups and their domain types,
  the CPU vendor, the SMBIOS chassis type, the active LSMs, and the state of the runtime enforcement. The machine's own
  software reports them. The M6 suite found two full bypasses by a lying attester: an Intel boot without
  `intel_iommu=on` that claimed an AMD CPU, and a boot with `iommu.passthrough=1` that claimed a tablet chassis to get
  the handheld exemption. Both were judged `met_on_virtual_tpm`.
- **Decision:** a fact that the attester reports can add a failure, but a pass never rests on it alone. In remote
  attestation IO-1 requires `intel_iommu=on` whatever CPU vendor is claimed, and the handheld exemption is granted only
  by an explicit policy of the verifier (`EvalContext.treat_as_handheld`), never by attester data. Local evaluation
  keeps the vendor rule and the exemption.
- **Rejected alternatives and why:** trusting the reported CPU vendor and chassis type: those were the two bypasses.
- **Consequences:** remote PM-2 can show a failure but never prove that the enforcement runs (D-009). MB-3 can show that
  the running command line differs from the measured one, never that it matches ([architecture.md](architecture.md)
  §4.1). Handhelds are never exempted in remote attestation ([threat-model.md](threat-model.md) R12). A virtual TPM
  never gives `met` (D-004).
- *Later (E-476, [D-219](#d-219)):* where the published initrd measured a state into PCR 11, the state is measured, not
  reported, and it decides K-2 to K-5, IO-1 and IO-2. This record stands for everything the attester reports.
- **Evidence:** E-021; [security report](../evidence/M6/security-report.md) (FIX-5, FIX-6);
  [checks.py](../src/tgos/policy/checks.py) (module docstring and IO-1).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-021, D-009; evidence/M6/security-report.md lines 102-103;
  src/tgos/policy/checks.py lines 1-19 and 1135-1146; docs/threat-model.md R12.

### D-024

**K-6: an explicit measured weakening counts even when it is the default; unreviewed words pass**

- **Status:** accepted.
- **Decided:** 2026-12-04 (in the [round-4b brief](../evidence/fixes/round4b/lead-brief.md)).
- **Context:** D-009 made K-6 count in the verdict. Round 4 reviewed which K-6 findings may stay
  advisory. Two words that K-6 counts, `proc_mem.force_override=always` and `debugfs=on`, are this kernel's defaults
  anyway.
- **Decision:** the advisory set of D-009 (`vfio_pci.ids`, `ima_appraise=`, `selinux=0`, `enforcing=0`) is accepted,
  each with its reason in `K6_ADVISORY` ([cmdline.py](../src/tgos/policy/cmdline.py)). `proc_mem.force_override=always`
  and `debugfs=on` stay counted: an explicit measured weakening is still a weakening. K-6 stays a reject list: a word
  that nobody reviewed passes. Three checks look for gaps for the TGOS kernel and image: the words the kernel reads
  outside its parameter tables, taken from its machine code; the keys that systemd, dracut and the image's other
  programs read; and a sweep that boots the kernel once with every parameter it knows (VIRTUAL, E-044, again on TGOS's
  real line in E-058).
- **Rejected alternatives and why:** not counting a word because it only states the default: as above. The records do
  not say whether an allowlist of known-good words was considered.
- **Consequences:** honest settings that weaken the system fail on purpose; the check's detail names the reason, and its
  advice says what to do ([threat-model.md](threat-model.md) R13 and R14). Words that were reviewed and are not counted
  are listed in `K6_REVIEWED`, each with its reason.
- **Evidence:** [round-4b brief](../evidence/fixes/round4b/lead-brief.md); E-044, E-058;
  [threat-model.md](threat-model.md) R14.
- Written down on 2026-12-14 from: evidence/fixes/round4b/lead-brief.md lines 36-39; src/tgos/policy/cmdline.py lines
  706-730; docs/threat-model.md lines 426-475; docs/architecture.md (K-6 note in §9); DEVELOPMENT.md E-044, E-058.

### D-025

**Round 4c: the code frozen for 0.1.2, four verifier limits documented instead of fixed**

- **Status:** accepted. The four limits still stand.
- **Decided:** 2026-12-07 ([round-4c brief](../evidence/fixes/round4c/lead-brief.md)).
- **Context:** Round 4b closed its 18 items, and its two reviewers still found gaps.
- **Decision:** the round closes exactly its list, with one independent test, and then the code is frozen for
  0.1.2. New findings are written down with a severity. Only a critical one stops the release: `met` or
  `met_on_virtual_tpm` reachable with protection weakened by one measured word, or a common honest machine rejected.
  Four limits of the development verifier are documented, not fixed: it keeps every appraised evidence body (disk
  space); it has no CPU limit per client address; two client addresses together can take all connection slots; and
  `usrhash=`, `roothash=` and `systemd.verity_*` are not judged, like `ostree=`.
- **Rejected alternatives and why:** none recorded.
- **Consequences:** the limits are written in [attestation-protocol.md](attestation-protocol.md) §2.1, §10 and §12 and
  in [threat-model.md](threat-model.md) §4.5 and R10. E-044 records the items of the list as closed.
- **Evidence:** [round-4c brief](../evidence/fixes/round4c/lead-brief.md); E-044.
- Written down on 2026-12-14 from: evidence/fixes/round4c/lead-brief.md lines 1-10 and 26-31;
  docs/attestation-protocol.md lines 84-89, 454 and §12; docs/threat-model.md §4.5 and R10; DEVELOPMENT.md E-044.

### D-026

**The firmware-log rules stay strict; a relaxation for incomplete logs waits for real logs**

- **Status:** accepted, to be decided again with logs of real PCs (roadmap task 7).
- **Decided:** 2026-12-08 (review of ordinary honest machines, HW-1 and HW-3; 0.1.5, E-052).
- *Decided further on 2026-12-15 by [D-107](#d-107) (E-213):* MB-1 stays strict, but a log that replays every PCR the
  policy reads (2, 4, 7, 8, 9, 14) and whose seal holds against the TPM's own PCR 0 to 9 no longer makes the other checks
  unknown, except MB-2 and K-1.
- **Context:** MB-1 requires that the replay of PCR 0 to 9 and 14 equals the TPM, although the policy reads facts only
  from PCR 4, 7, 8, 9 and 14. Some firmware writes an incomplete log; the known case is the Exit Boot Services events
  missing in PCR 5. On such a PC MB-1 fails at every start, and nearly every other check becomes unknown. A reviewer
  prototyped a less strict rule: replay only the five PCRs that are read, and compare IMA's `boot_aggregate` with the
  TPM's own PCR 0 to 9.
- **Decision:** the check stays strict; only its advice changed, and it names the firmware. `tools/check-windows-pc.py`
  finds such a PC from Windows before TGOS is installed. Firmware applications measured before shim also stay `NOT_MET`;
  that was an earlier decision (FF3-6), which the review confirmed.
- **Rejected alternatives and why:** building the relaxed rule in now: no log of such a PC was available to test it, and
  nobody knows whether Epic's service accepts such a log ([threat-model.md](threat-model.md) R13).
- **Consequences:** some honest PCs are `not_met`. That is a loss of availability, not a bypass. On the one physical PC
  whose log could be read, the whole log matches the TPM, and MB-1 passes under TGOS (PHYSICAL, E-053, E-064).
- **Evidence:** [honest machines review](../evidence/fixes/hands-on/honest-machines.md) (HW-1, HW-3);
  [threat-model.md](threat-model.md) R13; E-052, E-053, E-064.
- Written down on 2026-12-14 from: evidence/fixes/hands-on/honest-machines.md lines 393-404 and 446-451;
  docs/threat-model.md lines 386-395; DEVELOPMENT.md section 6 ("PCs with an incomplete firmware log"), E-052, E-053,
  E-064.

### D-027

**The installer: Anaconda ISO with the image inside; the kickstart writes the protected parameters**

- **Status:** accepted.
- **Decided:** 2026-12-03 (the first installation from an ISO, E-030); the language and disk choices of the delivered
  ISO on 2026-12-08 (E-051, E-052).
- **Context:** `lab/image-iso.sh` builds the ISOs with bootc-image-builder. Anaconda then installs the image with the
  kickstart command `ostreecontainer`, which does not read `/usr/lib/bootc/kargs.d`, and bootc later applies only
  changes of kargs.d ([image/README.md](../image/README.md#installation-media)).
- **Decision:**
  - The delivered ISO is interactive: the person installing chooses language, keyboard, time zone, disk and account.
    Nothing is erased without that choice; with two disks none is ticked beforehand
    ([review](../evidence/fixes/hands-on/interactive-iso-review.md)). The image is inside the ISO; the installation
    needs no network.
  - `installer/protected-kargs.ks` applies the deployed image's kargs.d parameters with `ostree admin instutil set-kargs
    --merge` and fails the installation if one is missing. It also writes the General entry, and
    `bluetooth.disable_ertm=1`, so that Bazzite's hardware setup does not restart the PC once more.
  - Like Bazzite's installer, the ISO queues the Universal Blue key as a MOK when Secure Boot is on; a person confirms
    it in MokManager.
  - The installer's packages come from Fedora 45's repositories, and every RPM is checked against the Fedora 45 key
    after each ISO build.
  - The installer ISO is not published; only the update images are public (README.md). *Later:* the ISO of 0.1.8 is published since 2026-12-16 ([D-100](#d-100)).
- **Rejected alternatives and why:** relying on `ostreecontainer` for kargs.d: it does not read them. `rpm-ostree
  rebase` from Bazzite: it does not read kargs.d either; `bootc switch` does. Why the ISO is not published is not
  recorded beyond "Only the updates are meant to be public".
- **Consequences:** an installed system boots protected from its first start (VIRTUAL, E-030, E-046). The ISOs are not
  reproducible. The key enrollment needs a person at the screen; on the first real PC the password was not on the screen
  that asked for it (PHYSICAL, E-063).
- **Evidence:** [image/README.md](../image/README.md#installation-media); E-030, E-046, E-051, E-052, E-063;
  [interactive ISO review](../evidence/fixes/hands-on/interactive-iso-review.md).
- Written down on 2026-12-14 from: image/README.md lines 132-175; README.md lines 83-87; DEVELOPMENT.md E-030, E-046,
  E-051, E-052, E-063 and section 5a; docs/architecture.md §7 ("Publication").

### D-028

**An older signed version is accepted: it is the way to take a bad version back**

- **Status:** accepted. The risk stays open on purpose. *Changed on 2026-12-23 by [D-304](#d-304), for the version after 0.1.10:* an older version does not come by itself any more, and a bad one is taken back by a new version with a higher number.
- **Decided:** 2026-12-08 (first review of the update path, UY-6).
- **Context:** bootc compares only digests, and a signature names the repository but neither the tag nor a date. So a PC
  accepts any signed TGOS image under the rule ([D-012](#d-012)), an older one too.
- **Decision:** no protection against older versions. Moving `stable` back to an older signed version is the project's
  emergency brake when a version turns out to be bad.
- **Rejected alternatives and why:** closing it: it is also the emergency brake (UY-6).
- **Consequences:** whoever can write to the package, or forge the TLS connection to the registry, can give PCs an old
  signed TGOS ([threat-model.md](threat-model.md) §4.6, [OPEN]). Bazzite has the same property. The brake does not reach
  every PC: a PC that already loaded the bad version starts it once, and a PC with local rpm-ostree changes goes back
  only within the same Bazzite base ([D-014](#d-014)). A version taken back was shown only in a container with test
  images and a test registry, not on GitHub (E-055).
- **Evidence:** [review record](../evidence/fixes/updates/review-0.1.6.md) (UY-6); [taken-back
  record](../evidence/fixes/updates/taken-back/README.md); E-055.
- Written down on 2026-12-14 from: evidence/fixes/updates/review-0.1.6.md line 24; docs/threat-model.md line 180;
  .github/workflows/image.yml lines 15-18; DEVELOPMENT.md E-055.

### D-029

**Going back: `hold`, Bazzite's rollback tools closed, no health check of TGOS's own**

- **Status:** accepted.
- **Decided:** 2026-12-08 to 2026-12-10 (the reviews of the update path; `ostree admin set-default` in 0.1.7, E-057).
- **Context:** With Bazzite's daily updater a rollback does not last: the updater stages the newest signed image again
  (PC-2, UY-1). Bazzite's updater app ("Rollback Last Update"), its Rebase page and the Bazzite Portal's rollback and
  "update track" actions roll back only until the next daily update, or rebase TGOS to stock Bazzite (PC-5,
  PC2-GUI-ROLLBACK, F1-PORTAL-ROLLBACK, F2-PORTAL-REBASE).
- **Decision:** `ujust tgos-updates hold` pins the running version. When the running version already follows that
  address, the helper makes it the next start: 0.1.6 with `bootc rollback`, 0.1.7 with `ostree admin set-default`. The
  updater app's rollback card is hidden and its Rebase page is off, and TGOS's own `bazzite-rollback-helper` explains
  the TGOS way and stops. TGOS adds no health check of its own: the automatic way back is Bazzite's greenboot.
- **Rejected alternatives and why:** `bootc rollback` in the helper: it refuses when the other version has local
  rpm-ostree changes, and the advice 0.1.6 then gave, `sudo rpm-ostree rollback`, puts a third, pinned version first,
  after which the updater loads the bad one again (REV4-R4). Bazzite's rollback and rebase tools as they are: the
  reasons in the context. An active health check: not added; the review left it at documentation (UY-7), and the records
  give no further reason.
- **Consequences:** a hang or a black screen does not trigger the way back; the user picks the previous version in the
  boot menu ([protected-gaming-mode.md](protected-gaming-mode.md) §6). *Corrected on 2026-12-15 (E-177, read in greenboot's
  source):* a hang at a new version's first start is never counted, because greenboot sets its counter only after a failed
  check. A hang after a failed check is counted, one start per restart. A kernel that GRUB cannot start at the first start
  after an update brings the previous version back in the same start, until the daily update loads it again
  ([KI-10](known-issues.md), [record](../evidence/fixes/boot-counting/README.md)). *Amended on 2026-12-15 by [D-112](#d-112) (`dev`,
  UNIT; VIRTUAL, E-204):* TGOS starts greenboot's count at the shutdown that writes an update into the boot menu, so a first start that never reaches
  the check is counted too. Since 0.1.7 every release build runs the helper
  against the real bootc, ostree and rpm-ostree in containers: 241 facts in 28 scenarios (VIRTUAL, E-057).
- **Evidence:** [review record](../evidence/fixes/updates/review-0.1.6.md); [architecture.md](architecture.md) §7;
  E-055, E-057.
- Written down on 2026-12-14 from: evidence/fixes/updates/review-0.1.6.md (PC-2, PC-5, UY-1, UY-7, PC2-GUI-ROLLBACK,
  HOLD-NOOP, F1-PORTAL-ROLLBACK, F2-PORTAL-REBASE, REV4-R4); docs/architecture.md lines 336-352;
  docs/protected-gaming-mode.md line 333; DEVELOPMENT.md E-055, E-057.

### D-030

**0.1.6 was published with known issues**

- **Status:** accepted. A decision for one release; 0.1.7 fixed the issues.
- **Decided:** 2026-12-09, after the fourth review of the update path.
- **Context:** The fourth review of 0.1.6 found faults in the helper `ujust tgos-updates`: `hold` in the newest version
  asked nothing, `nvidia` and `desktop` ended a hold, and one piece of advice was wrong in a rare state. The fifth
  review found one more that 0.1.6 has too (E-055).
- **Decision:** publish 0.1.6 with them as known issues, written in the guide, and fix them on `dev` for 0.1.7. The
  reason given: none of them lets an unsigned or untested image in or loses data, and the one rated important needs
  three rare things at once.
- **Rejected alternatives and why:** none recorded.
- **Consequences:** a PC that still runs 0.1.6 has these issues until it loads 0.1.7; the ways out are in
  [install-and-recovery.md §6](install-and-recovery.md#6-updates).
- **Evidence:** [review record](../evidence/fixes/updates/review-0.1.6.md) (fourth and fifth review); E-055, E-057.
- Written down on 2026-12-14 from: evidence/fixes/updates/review-0.1.6.md lines 70-80; DEVELOPMENT.md section 5a ("Known
  issues of 0.1.6"), E-055, E-057.

### D-031

**Tests record facts, judge them separately, and use the real programs**

- **Status:** accepted.
- **Decided:** 2026-12-03 to 2026-12-11, one lesson at a time (dates below).
- **Context:** Several tests passed or failed for the wrong reason. Each rule below names the experiment that showed it.
- **Decision:**
  - Each negative variant of an update test is its own image with its own digest (2026-12-03, E-037). Signatures attach
    to the manifest digest, so one image pushed under three tags carried the valid signature under every tag;
    `lab/image-update-test.sh publish` now stops if two digests collide.
  - Only refusal errnos (EPERM, EACCES, EKEYREJECTED, ...) count as a refusal, and a crashed probe helper is an error
    (2026-12-03, E-038). On the real PC a refusal counts only if the TPM itself gives the reason (2026-12-11, E-067).
  - Boot every kernel parameter instead of only reading sources (2026-12-08, E-044): three rounds of reading had missed
    `nolapic`, and one sweep takes 12 minutes. Run the sweep on TGOS's real protected line (2026-12-10, E-058).
  - Release scripts record facts, and `lab/release_judge.py` decides pass or fail (2026-12-08, E-045).
  - The automatic installation of every release is in German (2026-12-08, E-051, E-052): every system not set up in
    English was NOT MET, because TGOS's runtime hardening recognised the kernel's refusal by its English text.
  - Run the real tool, not a stand-in (2026-12-09, E-054): a stand-in accepts what the real tool refuses. The helper
    runs against the real bootc, ostree and rpm-ostree, and the signing scripts against the real skopeo, in every
    release build since 0.1.7 (E-057).
- **Rejected alternatives and why:** in each case the earlier way, for the failure named.
- **Consequences:** every release run records facts and judges them with `lab/release_judge.py`, installs in German, and
  runs the helper and the signing scripts against the real programs (E-045, E-052, E-057). The plan for 0.1.8 runs the
  sweep on the real line again for its new kernel (DEVELOPMENT.md section 5a). A new test is shown to fail on the old
  code ([CONTRIBUTING.md](../CONTRIBUTING.md), "Prove, then claim").
- **Evidence:** E-037, E-038, E-044, E-045, E-051, E-054, E-057, E-058, E-067; [physical security
  record](../evidence/physical/security-2026-12-11.md).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-037, E-038, E-044, E-045, E-051, E-054, E-057, E-058, E-067;
  evidence/physical/security-2026-12-11.md ("What this adds to the lab's results");
  evidence/fixes/updates/review-0.1.6.md (last section).

### D-032

**Device-unique data of real PCs stays out of the public repository**

- **Status:** accepted.
- **Decided:** 2026-12-02 (E-015: device-unique certificates kept out of the repository); applied to all evidence before
  it was published, on 2026-12-08 ([evidence/README.md](../evidence/README.md)).
- **Context:** The repository is public, since 2026-12-10. An EK certificate and EK public key are a permanent, globally
  unique hardware identifier, and a firmware log carries SMBIOS serial numbers and GPT GUIDs
  ([attestation-protocol.md](attestation-protocol.md) §12).
- **Decision:** the certificate and the firmware logs of the real PC are never part of the project; logs read from
  Windows stay on the PC (E-053). Evidence is redacted before it is committed: the Windows user name and the PC's
  network name are replaced by `user` and `lab-pc`, serial numbers are cut, the TPM's key names, register values and
  disk ids are cut in the physical results, and names, ids, room codes and network addresses in game logs are replaced
  by `<...>`. `lab/suite/physical.py` keeps its raw output, with the TPM's certificate and keys, in a folder only root
  can read, and writes `summary.txt` and `summary.json` for publishing.
- **Rejected alternatives and why:** publishing the raw output of the physical tests: it holds the TPM's certificate
  (`lab/suite/physical.py`), a permanent, globally unique identifier of the PC
  ([attestation-protocol.md](attestation-protocol.md) §12).
- **Consequences:** the real PC's certificate and firmware log cannot be checked again from the repository; the records
  give the results and say what was cut. Personal data that is already in the public history (E-061) can only be removed
  by rewriting that history, which is still to be decided ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)).
  [CONTRIBUTING.md](../CONTRIBUTING.md) rule 4 makes this a check before every push.
- **Evidence:** [evidence/README.md](../evidence/README.md); E-015, E-053, E-061, E-067.
- Written down on 2026-12-14 from: DEVELOPMENT.md E-015, E-053, E-061 and section 6 ("Personal data in the public
  history"); evidence/README.md lines 43-55; lab/suite/physical.py lines 21-22; docs/attestation-protocol.md §12.

### D-033

**A title is `fully_verified` only after a whole match**

- **Status:** accepted.
- **Decided:** 2026-12-11 (E-065).
- **Context:** Until then `fully_verified` asked for an anti-cheat-protected online session joined in Protected Gaming
  Mode. On 2026-12-11 a game with EAC joined one room in an EAC session on the real PC, for at most 33 seconds
  (PHYSICAL, E-065).
- **Decision:** `fully_verified` needs a whole match played in an anti-cheat-protected online session, in Protected
  Gaming Mode, with saved evidence. A room joined for seconds never qualifies, nor does an executable that only
  launches. `bench/gen_game_matrix.py --check` refuses `fully_verified` without an evidence list of existing files.
- **Rejected alternatives and why:** the earlier definition, which asked only for joining a protected session (E-065).
- **Consequences:** no title is `fully_verified` ([game-compatibility-matrix.md](game-compatibility-matrix.md)). The
  first one is roadmap task 5. *(Updated on 2026-12-15: Fortnite became the first, from two whole matches won on the
  development PC in Protected Gaming Mode, E-122.)*
- **Evidence:** E-065; [games record](../evidence/physical/games-2026-12-11.md);
  [bench/gen_game_matrix.py](../bench/gen_game_matrix.py).
- Written down on 2026-12-14 from: DEVELOPMENT.md E-065; bench/gen_game_matrix.py lines 24-30 and 79-84; the same file
  at commit 5a10286, lines 25-28.

### D-034

**A first-hand report without a record is listed apart from runs and has no level**

- **Status:** accepted.
- **Decided:** 2026-12-15 (a first-hand report on Fortnite, [record](../evidence/first-hand-reports/fortnite-2026-12-15.md)).
- **Context:** A first-hand report said that Fortnite runs on TGOS and can be played fully, with no version, mode, machine, match
  or log. The `runs` list of the game matrix needs a place (`PHYSICAL` or `VIRTUAL`) and an evidence file, and it feeds the
  "titles have been run" count. `fully_verified` needs a whole match with saved evidence ([D-033](#d-033)).
- **Decision:** a new optional field `reports` in `data/games/games.yaml` (date, by, result, an evidence file under
  `evidence/` that says what is missing). `bench/gen_game_matrix.py` validates it and renders it in its own section,
  "Reported, not recorded". A report is not a run: it adds no row to "Run on TGOS", changes no count and no status.
  A statement without linked evidence has no verification level ([status.md](status.md#verification-levels)).
- **Rejected alternatives and why:** (1) a `runs` entry marked PHYSICAL: the machine and the version are not known, and
  that would be the overclaim that [CONTRIBUTING.md](../CONTRIBUTING.md) rule 2 forbids. (2) A new verification level such as
  "OWNER-REPORTED": a level would suggest a ranking between a report and a log, and every later report would need a
  place in it. (3) Leaving it out of the matrix: the documents said "Fortnite has not been started", which the
  report now contradicts, so silence would make them wrong in the other direction.
- **Consequences:** Fortnite stays `platform_requirements_satisfied`. One recorded match, with the list in the report,
  turns the report into a run and, if the match was whole, into the first `fully_verified` row (roadmap task 5).
  *(Updated on 2026-12-15: the PC's own logs were read afterwards and recorded the runs; E-122 made Fortnite
  `fully_verified`. The report itself still counts for nothing.)*
- **Evidence:** [the report](../evidence/first-hand-reports/fortnite-2026-12-15.md);
  [bench/gen_game_matrix.py](../bench/gen_game_matrix.py); `test_reports_are_shown_apart_and_change_nothing` in
  [bench/tests/test_bench.py](../bench/tests/test_bench.py).

### D-036

**The automatic updates skip a version that greenboot took back on this PC**

- **Status:** accepted. It adds to [D-029](#d-029) and changes none of it.
- **Decided:** 2026-12-15 (E-087).
- **Context:** greenboot takes a new version back by itself after it failed its start-up health check at four starts. The daily
  update (`uupd`) follows `stable`, which still names the failed version, so it loads that version again the next day, and after
  the next restart the PC goes through the failed starts once more. That repeats every day until the user finds `ujust
  tgos-updates hold` ([install-and-recovery.md](install-and-recovery.md) §6), and a hold then stops every later version too,
  security fixes included, until the user ends it.
- **Decision:** `/usr/libexec/tgos/tgos-failed-updates`. greenboot runs it after every healthy start (`green.d`): if greenboot
  wrote "FALLBACK BOOT DETECTED!" into the journal of this start, which it does only after its own way back from failed health
  checks, the digest of the version it left goes on a list in `/var/lib/tgos/failed-updates.json`. A listed version that has now
  started healthy comes off it. The daily update (`uupd.service`) and an update started in Bazzite's updater app
  (`uupd-manual.service`) run it before and after, each with its own note (`ExecStartPre=-`, `ExecStopPost=-`, `%N`): if this
  run loaded a listed version for the next start, `rpm-ostree cleanup --pending` removes it again. The PC keeps following its
  address, and the next version that is published, with another digest, is loaded as usual. A version loaded by hand (`sudo
  bootc upgrade`) before the update stays, so the user can try it once more. Another change loaded by hand before the
  update (`rpm-ostree install`, kernel parameters) was replaced by the update and goes with it, and so does a `ujust tgos-updates` switch or an earlier update that was loaded; since E-172 the journal names it (KI-92). The build stops on a greenboot that was not read
  for this (0.16.4 to 0.16.7).
- **Rejected alternatives and why:** (1) An automatic `hold` after the way back: it stops every later version, so a PC would
  miss the fixed version and every security fix until the user acts. (2) A health check of TGOS's own: still not added, for
  D-029's reasons; this change only remembers greenboot's verdict. (3) Recording in the failed version (`red.d`): the failed
  version may not have the program; the version that came back is the one installed before, which is the one that has it. (4)
  Noting greenboot's other way back too, when GRUB started another version than the loaded one ("GRUB kernel fallback
  detected"): greenboot cannot tell a version that GRUB could not start from a choice in the boot menu, and a user who picked
  the older entry has not seen the new one fail. It is logged and not noted. (5) Reading greenboot's GRUB variables instead of
  its words: they are cleared during the way back. (6) greenboot's message of the day (`/etc/motd.d/boot-status`): it says the
  same for both ways back.
- **Consequences:** a version that failed here for a passing reason (a watchdog restart during the first starts, for example) is
  skipped until a newer one is published or the user loads it by hand. If the project moves `stable` back to a version that is
  on this PC's list ([D-028](#d-028)), this PC does not load it; it stays on the version it runs. The drop-ins give
  `uupd.service` and `uupd-manual.service` 180 s to stop instead of Bazzite's 15 s, so that the removal fits: a shutdown during
  an update may wait that long. A shutdown or restart while an update is running may still start the listed version once; greenboot then takes it back
  again. Corrected on 2026-12-15 (E-132): this record said that `ostree-finalize-staged.service` and the update's stop are not
  ordered. They are, through `basic.target`: the update's stop, with its `ExecStopPost=`, ends before ostree writes a loaded update
  into the boot menu (read in the units, not seen). What was open is rpm-ostree's service, which goes on loading the update after
  the updater was stopped, and which may be stopped or not running; see [D-061](#d-061). `ujust update` shows
  only uupd's own lines (read in Bazzite's source, not seen), so the line that says the version was removed again is in the
  journal only. The list holds 20 versions at most. Not shown yet: a real greenboot way back with the program in place
  (VIRTUAL); greenboot's words were read in its source, not seen in the program. *Later, 2026-12-15:* both were seen once in a VM
  (VIRTUAL, case 8 of E-170's lab run, [record](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15)): greenboot 0.16.6 went back by itself, the
  program noted the version from greenboot's words, and the next daily update's reload was removed. Its one failed check is
  [KI-116](known-issues.md)'s. The update's stop before ostree's finalization was seen at case 7's shutdown. Not shown on a PC.
  *Later (E-503):* the removal was tried once, and rpm-ostree gives up at once while another program holds ostree's lock, as greenboot's `bootc` does at every
  shutdown ([KI-283](known-issues.md)). It is now tried again for up to 180 s, each time on a list read anew. While that lasts,
  and after it if the removal fails, a note in `/run/tgos` says that an update loaded this version: neither the other updater nor the next update of the same start
  takes it for one that was loaded by hand, and both try again. The note ends when TGOS or the next update finds the version gone. A person who
  removes it and loads it again before that is not obeyed: the next daily update takes it away once more, and says so in the journal (UNIT).
- **Evidence:** E-087, [record](../evidence/fixes/failed-updates/README.md); `tests/test_failed_updates.py`; [D-029](#d-029);
  [fallback log of 0.1.7](../evidence/M5/0.1.7/fallback.txt) (greenboot's lines of a way back).

### D-040

**K-6 judges the measured line as the kernel, systemd, dracut and kmod read it**

- **Status:** accepted; amends [D-009](#d-009) (what K-6 reads). UNIT. The ports of the user-space readers are
  THEORETICAL. Independent review (E-095): needs fixes; the second round fixed RC-1 to RC-5 and the debug units, below.
- **Decided:** 2026-12-15 (E-091); amended 2026-12-15 (E-095).
- **Context:** D-009 made K-6 count the words of the measured line that weaken a protection or take over the boot. K-6
  read the line only as the kernel splits it (`next_arg()`: only `"` quotes, a backslash is an ordinary character, a
  bare `--` ends the kernel's parameters). Programs in user space read `/proc/cmdline` themselves, to its end, with other
  rules: systemd also takes `'` as a quote, kmod reads `module.param=value` after `--`, and dracut and `systemctl
  switch-root` read on after a second `--`. A line that the kernel reads as one parameter can hold a word that user
  space applies, and K-6 passed it (audit CMD-1 and CMD-2, [KI-60](known-issues.md); four more of the class were found
  while fixing). Only lines without `tgos.mode=protected` were affected: the protected entry's clean-line rule forbids
  quotes, backslashes and a bare `--`.
- **Decision:** K-6 also judges the line in four user-space readings (systemd, an older systemd that unescapes a
  backslash, dracut's `dracut-getarg`, a shell's field splitting) and in kmod's reading of module options. The words
  that user space applies (`_USERSPACE`: `rd.break`, `rd.shell`, `systemd.debug_shell`, `systemd.break`, `init` and the
  others) are judged by the rules of `DANGEROUS` in every reading, because which program applies which word is not
  modelled. A counted module parameter (`_MODULE_OPTIONS`, a name decides whatever the module part is, so that an alias
  cannot hide it), kgdb's switches and `virtio_mmio.device` are judged in kmod's reading. A finding is added only where the
  kernel's own reading did not already judge the same name and value, so an honest line gives the findings it gave
  before. On a protected line the unit-control words are judged in the user-space readings too. The readers' rules are
  ports of systemd 262, dracut 111 and kmod 34, the versions of the 0.1.8 image. The first round wrote them from memory;
  the independent review compared them with the sources and found two wrong (RC-1: kmod ends an option at every C space
  character, not only at space and newline; RC-2: `dracut-getarg` splits with the kernel's character table, which
  includes 0xA0). Both are corrected. systemd reads the line with its trailing newline (RC-4), and dracut's
  `getcmdline()` joins the lines with spaces and adds one at the end.
- **Rejected alternatives and why:** a K-6 finding for any quote character, backslash or `--` on every line. It would
  be simple and would close the class, but it would fail honest lines that quote a value (a quoted value is one word for the kernel), while the protected entry already has this rule where TGOS writes the line. Judging each word in each reading fails only a line that some reader
  reads as a dangerous word. Not modelling which program reads which word was kept because it fails closed.
- **Consequences:** a line that no reader reads as a dangerous word keeps its verdict: all 151 distinct lines recorded in
  the repository give identical findings before and after ([record](../evidence/audit-2026-12-15/fixes/cmdline.md)). K-6
  is still a reject list ([D-024](#d-024)). The code carries the readers' rules, which must follow systemd, dracut and
  kmod when they change; a test keeps `_MODULE_OPTIONS` in step with `DANGEROUS`. Whether the programs really read a line
  this way is not shown: the record lists the lab boots that would show it. The ports now follow the sources, which the
  reviewer and the second round read; still no boot has run them (THEORETICAL).
- **Amendment, the debug units (E-095):** off the protected entry, `systemd.wants=debug-shell.service` starts the root
  shell of `systemd.debug_shell`, but K-6 passed it. systemd's debug generator turns `systemd.debug_shell` into "the boot
  wants `debug-shell.service`" and `systemd.break=<name>` into "wants `breakpoint-<name>.service`"; the unit words are
  those words by another name. K-6 now counts, on every line, the debug units (`debug-shell.service` and the four
  `breakpoint-*.service` units, `DEBUG_UNITS`) when they are named by `systemd.wants=`, `rd.systemd.wants=`,
  `systemd.unit=` or `rd.systemd.unit=` (a name without a unit type gets `.service`, as systemd mangles it), and by
  systemd's `--unit` in init's arguments (`init_argv_debug_units()`; the lab saw systemd 262 take `--un` for `--unit`). They
  count in the kernel's reading, after `--` and in every user-space reading.
- **Considered and not changed:** `emergency`, `rescue`, `single`, `s`, `S`, `1`, `-b`, `systemd.unit=emergency.target`
  and `systemd.unit=rescue.target` still count only on the protected entry (IMG-1, [D-009](#d-009)). On a General-mode
  line they give a root shell at boot: the root account is locked, and `coreos-sulogin-force-generator` opens sulogin for
  exactly these words. But the PC's owner already has root on it, and those modes do not start the normal session, so
  they are no way to a game with a hidden change. A distribution may also boot with `systemd.unit=` of its own. The other
  unit-control words (`systemd.mask=`, `systemd.run=`, `systemd.setenv=` and the rest of `UNIT_CONTROL`) and
  `systemd.wants=` of any other unit stay uncounted off the protected entry: the generator's whole source was not read,
  and a getty asks for a login. Counting them on every line would be a further change to D-009.
- **Evidence:** E-091, E-095; [record](../evidence/audit-2026-12-15/fixes/cmdline.md); [review](../evidence/audit-2026-12-15/review/cmdline/README.md);
  `tests/test_audit_cmdline.py` (187 tests); [INV-12](security-invariants.md#inv-12); [KI-60](known-issues.md).

### D-041

**The EK pseudonym is computed over the key, version 2**

- **Status:** accepted. UNIT. Independent review (E-095): no fault found; the reviewer's test, over every encoding of one key,
  gives one pseudonym.
- **Decided:** 2026-12-15 (E-094).
- **Context:** `subject.ek_pseudonym` was an HMAC, with the verifier's secret, over the `ek_public` bytes of the request.
  Nothing checks those bytes against the certificate, only the key, `nameAlg` and the symmetric definition are used by
  the certificate check and by MakeCredential. One TPM sent its EK as `TPM2B_PUBLIC` and as a bare `TPMT_PUBLIC` and got two
  pseudonyms; in `report` mode, with other `authPolicy` or attribute bytes or an explicit exponent 65537, as many as it
  wished. A ban or rate list by pseudonym could be evaded (audit TPM-2 and VER-2, [KI-65](known-issues.md)).
- **Decision:** the pseudonym is the first 32 hex digits of HMAC-SHA256 with the pseudonym key over
  `b"tgos-ek-pseudonym-v2\x00"` followed by the DER SubjectPublicKeyInfo of the EK's public key. It is computed once in
  `create_session`, after MakeCredential has used the key, and stored in the session. The label makes it version 2.
- **Rejected alternatives and why:** canonicalising the request bytes (re-encoding the public area in one form) and
  keeping the HMAC over them. In `report` mode the attribute bytes and `authPolicy` are left unchecked, so a canonical
  form would have to drop or fix them, and every future field would need a rule. The key is what only the TPM that holds
  it can use, and it is all that the check reads.
- **Consequences:** every pseudonym changes value once, also for a verifier that keeps its `ek-pseudonym.key`.
  `tgos verify-result --expect-ek-pseudonym` values that a relying party saved, ban and rate lists, and the
  `ek_pseudonym` in a verifier's `audit.jsonl` across the upgrade no longer match; the pseudonyms in `evidence/M5`,
  `evidence/M6` and `evidence/fixes` stay as recorded (version 1). No test or lab script depends on an old value. The
  pseudonym is still different for each verifier (its own secret), so [INV-19](security-invariants.md#inv-19)'s limit on
  linking is unchanged.
- **Evidence:** E-094; [record](../evidence/audit-2026-12-15/fixes/verifier.md); `tests/test_audit_verifier.py`
  (`test_tpm2_*`); [attestation-protocol.md section 5.2](attestation-protocol.md#52-response--the-signed-attestation-result).

### D-042

**An EK leaf must be for an EK**

- **Status:** accepted; extends [D-005](#d-005). UNIT. Independent review (E-095): needs fixes; the second round added
  EKU chaining (below) and [D-043](#d-043).
- **Decided:** 2026-12-15 (E-093); amended 2026-12-15 (E-095).
- **Context:** D-005 made TPM-1 pass for a certificate whose chain reaches a physical anchor. The leaf's purpose was not
  checked: an EKU without the EK purpose, `cA=TRUE` or `keyCertSign` only added a warning, and an intermediate was used
  outside its dates, with no path length, with no `keyCertSign`, and with unknown critical extensions ignored. A DICE
  alias or TLS client certificate issued under a physical anchor gave TPM-1 PASS and `met`; that a real hierarchy
  certifies a key its owner can use is not shown (audit EK-1 to EK-5, [KI-62](known-issues.md)).
- **Decision:** these are problems, not warnings. The leaf must have the EK purpose `2.23.133.8.1` in its EKU
  (`anyExtendedKeyUsage` alone is not enough), or, without an EKU, a TCG subjectAltName that names a TPM maker; it must not
  be a CA and must not allow `keyCertSign` or `cRLSign`. Every intermediate must be within its validity period (a renewed
  copy that the TPM sends is used instead of an expired stored one), keep its `pathLenConstraint` (self-issued certificates
  do not count, RFC 5280 6.1.4 l) and have `keyCertSign` (no keyUsage means it may sign). A critical extension that is
  not on a short known list (basicConstraints, keyUsage, extendedKeyUsage, subjectAltName, certificatePolicies and six
  more that TGOS knows to restrict nothing) makes a leaf or an intermediate unusable. One strict reader reads the
  extensions of every certificate and raises only `ValueError`.
- **The leniency:** a leaf with no EKU, `cA=FALSE`, no signing key usage and a TCG subjectAltName that names a TPM maker is
  still accepted, with the old warning. The TCG EK Credential Profile makes the EKU optional, and older TPMs leave it out.
  Refusing it would reject EK certificates that nobody here has seen.
  The cost: a real hierarchy that issued such a certificate for a key that is not an EK would pass. None is known. No real
  EK certificate without an EKU is stored; the rule rests on the TCG profile and on the test SimTPM ([KI-62](known-issues.md)).
- **Rejected alternatives and why:** (1) A per-anchor purpose in `data/tpm-roots/index.json`, to ask for the EKU only under
  some anchors (DICE, Pluton, OPTIGA). `tools/tpm_roots.py` writes that file again and would drop a field added by hand;
  the DICE path is closed without it (a leaf without the EK EKU needs the subjectAltName); and an anchor-specific rule
  could refuse real certificates that nobody has seen. (2) Requiring the EKU always: see the leniency.
- **Consequences:** the PHYSICAL `met` of E-064 came from the code of 0.1.7. The PC's on-die certificates are not stored,
  so it is not shown that they pass; a failure gives `not_met`, never a false `met`, and needs a PHYSICAL re-check.
  Chains through the Infineon intermediate that expired on 2025-10-20 are refused now, and 36 AMD fTPM paths have no
  anchor ([KI-68](known-issues.md); since E-096 and [D-044](#d-044) they reach the AMDTPM roots). Chains through the expired Infineon intermediate are refused only for a certificate
  dated after it expired ([D-043](#d-043)).
- **Amendment, EKU chaining (E-095, RE-1):** the first round judged only the leaf, so a CA whose EKU restricts its key to
  other purposes could issue a certificate with the full EK profile. The reviewer's case is a DICE Embedded CA (`cA=TRUE`,
  `keyCertSign`, the EKU `tcg-dice-kp-eca` only): under a physical anchor its leaf gave `trust=physical`, TPM-1 PASS and
  `met`. Now an intermediate (strict, or a pinned non-strict one) that has an EKU must name `tcg-kp-EKCertificate`
  (`2.23.133.8.1`) or `anyExtendedKeyUsage`; an intermediate without an EKU is not restricted (RFC 5280 4.2.1.12). All 199
  stored CA certificates that carry an EKU name `2.23.133.8.1`, so no stored path changes. *Corrected on 2026-12-15:* the CAs that
  come from the TPM were not looked at; Intel PTT's carry `2.23.133.8.12` only, and the development PC's chain was refused
  (KI-90, [D-066](#d-066)). The no-EKU leniency (above)
  also needs a TPM maker from `TPM_MANUFACTURERS` (RE-2), not any value; a real maker missing from that table of 21 is
  refused when its EK certificate has no EKU.
- **Accepted risks of the amendment:** (1) a DICE CA with no EKU and no critical DICE extension looks like any EK issuing
  CA and still issues. *Narrowed on 2026-12-15 by [D-105](#d-105) (E-210):* a CA that carries DICE evidence now needs the
  EK purpose, or one of Intel's own anchors; a CA with neither an EKU nor DICE evidence still issues. (2) If a genuine DICE-based PTT (Intel's Nova Lake, say) has its EK certificate issued by a
  CA whose EKU names DICE purposes only, TGOS refuses it: TPM-1 fails, `not_met`, never a false `met`. None is stored or
  seen; a PHYSICAL check on such a PC would show it (THEORETICAL).
- **Not done: anchoring the DICE hierarchy at Intel's DICE SubCA instead of the DCP root.** `physical/intel/Intel_DICE_SubCA_CAID343_1_001.cer`
  is already an anchor, and it is the only stored certificate that names `DCP DICE Global Root CA` as its issuer. The walk
  checks the anchors first, so both copied `DICE_CSME_NVL_P_*` paths already end at the SubCA, and removing
  `physical/intel/DCP_DICE_Global_RootCA.cer` would change no stored path. It was not done because it is not small:
  `tools/tpm_roots.py import-trustedtpm` writes `physical/` and `index.json` from Microsoft's package, which holds the DCP
  root, so the next refresh would bring it back unless the tool gets an exclusion list; the anchor count (52) is written
  in `data/tpm-roots/README.md` and in documents; and it would refuse a genuine DICE TPM of another DCP licensee, which
  Windows accepts (from memory, THEORETICAL). It also does not help against an Embedded CA under Intel's own SubCA. If the
  project wants it, it needs its own record: the exclusion list in `tools/tpm_roots.py`, a test that the DCP root is no
  anchor, and the documents' counts.
- **Evidence:** E-093, E-095; [record](../evidence/audit-2026-12-15/fixes/ekcert.md); [review](../evidence/audit-2026-12-15/review/ekcert/README.md);
  `tests/test_audit_ekcert.py` (101 tests); [INV-08](security-invariants.md#inv-08); [data/tpm-roots/README.md](../data/tpm-roots/README.md).

### D-043

**An EK intermediate must have been valid when it issued its child**

- **Status:** accepted; amends [D-042](#d-042) (EK-2). UNIT.
- **Decided:** 2026-12-15 (E-095, finding RE-4).
- **Context:** the first round of EK-2 refused an intermediate outside its validity period now, while an EK certificate
  outside its own dates is only a warning. TPMs outlive the CAs that certified them. `IFX_TPM_EK_Intermediate_CA_01`
  expired on 2025-10-20 and `_CA_02` expires on 2026-12-21: with that rule every TPM they certified is refused from then
  on, a false `not_met` (never a false `met`).
- **Decision:** an intermediate of an EK certificate path is used if it is valid now (RFC 5280 6.1.3 (a)(2); the child's
  dates are not compared, so a renewed copy with a later `notBefore` is still used). If it has expired, and the
  `notBefore` of the certificate it signed (its child, not the EK certificate) lies inside its period, it is used with a
  warning ("expired on ...; it was valid on ..., the notBefore of the certificate it issued"). It is refused if it is not
  yet valid, or if it expired and the child's `notBefore` lies outside its period. Each intermediate of a path is judged at
  the `notBefore` of its own child. Pinned non-strict intermediates follow the same rule. Anchors keep "valid now" (a
  separate choice: it refuses the chains of `IFX_TPM_RootCert_008`, expired 2018-11-20).
- **Risk accepted:** a leaked key of an expired intermediate can sign a certificate dated back into the intermediate's
  period, and TGOS accepts it with a warning. The first round refused it, and `e091fe0` accepted it without a warning (it
  did not check the dates of strict intermediates). The EK certificate's own dates were already only a warning, for the
  same reason. TGOS has no trusted time of issuance and checks no revocation, so a leaked CA key, expired or not, signs
  whatever dates it likes; an expired CA's period bounds only the dates its certificates claim. The defence against a
  leaked CA key is to take it out of `data/tpm-roots`. (That does not stop a copy of the CA that the TPM sends. Since
  E-237, [D-119](#d-119), the verifier refuses a CA that the trust set's revocation list names, wherever it comes from.)
- **Rejected alternatives and why:** (1) RFC 5280's rule for intermediates ("valid now"), which was the first round: it
  refuses honest TPMs of two Infineon intermediates. (2) No check of an intermediate's dates at all, as `e091fe0` did for
  strict intermediates: a CA that is not yet valid, or a child dated outside its issuer's period, was accepted.
- **Consequences:** the stored chain check gives the same paths as before for the stored data (the copied Infineon path is
  dated after `_CA_01` expired, so it is still refused); the warning is shown by a test with the real `_CA_01` and
  `_CA_02` ([KI-68](known-issues.md)). A real TPM that Infineon certified has not been seen with these checks.
- **Evidence:** E-095; [record](../evidence/audit-2026-12-15/fixes/ekcert.md#re-4-an-intermediate-that-expired-after-it-issued-d-043);
  `tests/test_audit_ekcert.py` (`test_re4_*`, `test_control_re4_*`, `test_kill_m9_*`); [INV-08](security-invariants.md#inv-08).

### D-044

**Trust anchors from outside the signed package**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-15 (E-096, [KI-68](known-issues.md)).
- **Context:** `data/tpm-roots` comes from Microsoft's Authenticode-signed TrustedTpm package. The package ships 36 AMD
  fTPM intermediates that name the issuer `CN=AMDTPM,O=Advanced Micro Devices,ST=CA,L=Sunnyvale,C=US,OU=Engineering`, but
  not the roots with that name. No stored anchor had it, so no AMD fTPM EK chain reached an anchor: `trust=untrusted`, a
  false `not_met` on AMD fTPM PCs (never a false `met`). The intermediates' AIA URLs lead to the two roots. Plain HTTP
  proves nothing by itself.
- **Decision:** a certificate from outside the package is stored as an anchor only if all of this holds: it is one strict
  X.509 certificate; it is self-signed and the self-signature verifies; it is a CA (`cA=TRUE`, `keyCertSign` if it has a
  keyUsage); it is not stored yet (same SHA-256 or same public key); and its key verifies, with the issuer name matching
  exactly, at least one stored intermediate that came from the signed package. `tools/tpm_roots.py add-anchor` checks this
  and writes an index entry with its own `source` (URL, fetch date, the check, the intermediates it verifies). The two AMD
  roots, fetched on 2026-12-15 ([raw files](../evidence/fetched/amd-ftpm-aia-2026-12-15/README.md)), are stored this way:
  the RSA-2048 root verifies the 18 `AMD-fTPM-RSA-*` intermediates and the ECC P-256 root the 18 `AMD-fTPM-ECC-*` ones.
  They are trusted because of (1) and (2) together: (1) each is self-signed, and (2) its key verifies intermediates that
  came in Microsoft's signed package. Anyone can build a certificate that carries a public key; only the self-signature
  under that key needs the private key. So a self-signed certificate under a key that signed Microsoft-shipped
  intermediates can only be made by the holder of that key. (3) The RSA root's key id `578c545f...` is named in a public
  article about AMD's fTPM PKI; that is corroboration only, not independent evidence: the key id is the SHA-1 of the key
  and already appears as the authority key id in all 36 package intermediates. The transport proves nothing. `import-trustedtpm` deletes `physical/` and
  `intermediates/`: it now saves such anchors first and re-adds each through the same checks against the new intermediates;
  one that fails is dropped and printed.
- **Rejected alternatives and why:** (1) Leave AMD fTPM untrusted: every AMD fTPM PC would get a false `not_met`, and the
  fix is one pair of public certificates. (2) Store the 36 intermediates themselves as anchors: it would give narrower
  trust (only those 36, not every CA the roots' keys signed) and needs no input fetched over HTTP. It would cost the
  walk's checks on those 36, because an anchor's `pathLen`, `keyCertSign` and EKU are not read, and the root's validity
  period would no longer bound them; each refresh would also have to treat 36 files as anchors. The roots were chosen
  because this keeps the walk's checks on the intermediates and keeps the chain shape the TPM sends; the wider trust is
  accepted below, not denied. (3) Fetch the roots at run time (AIA): the verifier would trust a network answer over
  plain HTTP and would need the network. (4) Trust a certificate from any URL that is self-signed and has the right name:
  anyone can make such a certificate; the key must verify a package intermediate.
- **Risk accepted:** the check shows that the new root's key signed intermediates of the signed package, not that AMD
  published the root. If Microsoft's package held an intermediate signed by someone else's key, the matching root would be
  accepted. Anchors' own constraints (pathLen, keyUsage, EKU) are not read, as for every anchor. **Wider trust than the
  package lists (RK-1):** as anchors, the two AMDTPM roots admit every CA that the two AMDTPM keys ever signed, including
  a CA that the TPM sends in its own chain (`extra_intermediates`), not only the 36 intermediates in Microsoft's signed
  package, and revocation is not checked (CRL and OCSP at `ftpm.amd.com` exist and are not used; since E-237,
  [D-119](#d-119), the verifier reads a stored revocation list, but the CRL address that the 36 intermediates name
  answers HTTP 400, so nothing of the two AMDTPM roots is in it, [KI-145](known-issues.md)). What still limits it:
  the walk's EKU chaining (D-042), `pathLen`, `keyCertSign`, the validity period of each CA, and the profile of the leaf
  EK certificate. Both roots expire before all 36 intermediates: the RSA root on 2039-10-23 (its 18 intermediates run to
  2042-2049) and the ECC root on 2041-01-01 (its 18 run to 2042-2049). After those dates these paths stop reaching an
  anchor, unless AMD publishes renewed roots.
- **Consequences:** the stored chain check gives 340 of 341 intermediates `ok`; the one refused is Infineon `_CA_01`
  (dated after it expired, D-043). Anchors: 54. No real AMD fTPM EK certificate was checked (UNIT, not PHYSICAL).
- **Evidence:** E-096; [record](../evidence/audit-2026-12-15/fixes/ki68.md); `tests/test_tpm_roots_supplementary.py`;
  [data/tpm-roots/README.md](../data/tpm-roots/README.md).

### D-045

**A player's own games are matched with the game list on the PC, from Steam's files, by the list's status only**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-100).
- **Context:** The game list (`data/games/games.yaml`) says for 45 titles whether their anti-cheat has a Linux path. The dashboard showed
  all 45 in the list's order. A player who wants to know which of their own games they can play on TGOS, and which need Windows, had to
  look each one up. A player decides this before installing TGOS and before starting a game.
- **Decision:** `tgos games` (`src/tgos/games.py`), `ujust tgos-games` and the dashboard's Games page read the Steam libraries of the
  user who runs them (native, Flatpak, Snap, and every library named in `libraryfolders.vdf`), match the installed apps by their Steam app
  id, and show for each listed game one of five headlines that follow only the list's status: "Played on TGOS", "Linux path open", "No
  Linux path yet", "Needs Windows", "Unknown". A way of playing that has no Steam app of its own (FACEIT for Counter-Strike 2) is named
  through a new optional field, `played_via_steam_appid`. A game that is not on the list gets no judgement. The command reads files
  only: it runs no program, uses no network, sends nothing, refuses root and shows the home directory as `~`. The texts never say that a
  game works or is supported, and every output ends with the note that the publisher and the anti-cheat decide on their servers.
- **Rejected alternatives and why:** (1) Judging a game by this PC's measurements as well: that is the job of `tgos status` and the
  dashboard's checks, which already show it per game; the advice only points to `ujust tgos-status`. (2) A community list of anti-cheat
  games (for example areweanticheatyet.com) for the games that are not on TGOS's list: its entries are not reviewed by the project, and
  showing them next to the reviewed ones would blur what TGOS has checked. It can come later as a separate, labelled source. (3) Valve's
  Steam Deck rating for every installed game: it needs the network, and a rating is about Valve's hardware, not TGOS (the list's header
  says so). (4) Reading Epic Games Launcher, Heroic and Lutris now: their formats on Linux were not checked; Steam covers 40 of the 45
  titles (KI-70). (5) Running the scan as root through `pkexec`, like `tgos status`: it reads a user's own files, and a root process
  that parses files a user controls is a risk with no gain.
- **Consequences:** The dashboard reads paths that the user controls for the first time. It does so in a separate thread with a 3 s
  limit, so a sleeping or missing disk cannot hold up the window. The output of `tgos games --json` and of the dashboard's
  `--dump-model` contains the player's game names; `--no-library` leaves the library out of the dashboard's.
- **Evidence:** E-100; [independent tester's report](../evidence/games/prover/PROVER.md), [fixes](../evidence/games/FIXES.md),
  [tests](../evidence/games/unit-tests.txt); `tests/test_games_library.py`.

### D-046

**`tgos games` reads Epic games from Heroic and legendary; the Windows pre-check names the games to keep on Windows**

- **Status:** accepted. It adds to [D-045](#d-045) and changes none of its rules.
- **Decided:** 2026-12-15 (E-101).
- **Context:** D-045 read only Steam (KI-70). Fortnite, VALORANT and League of Legends have no Steam app, and they are what many
  players ask about first. On Linux, Epic games are installed with Heroic or legendary, which share one file format. VALORANT and
  League of Legends cannot be installed on Linux at all (their anti-cheat, Vanguard, runs only on Windows), so the moment a player needs
  to hear about them is before installing TGOS, on Windows, where `tools/check-windows-pc.py` already runs.
- **Decision:** (1) On Linux, `tgos games` and the dashboard also read legendary's `installed.json` (Heroic's own copy, Heroic's Flatpak
  and legendary's own folder) and match an Epic game by its AppName through a new optional field of the game list, `launcher_ids`
  (`epic: [Fortnite]`, `riot: [valorant.live]`, `riot: [league_of_legends.live]`). (2) The Windows pre-check reads Steam's libraries,
  the Epic Games Launcher's `Manifests\*.item` files and the Riot Client's `Metadata` folder with the same code, and prints which of the
  player's listed games to keep on Windows. The game names go to the screen only; its `--json` file gets one count per status. The games
  never change its exit status. (3) A game found through Heroic or legendary whose open path is EAC Linux v2 gets one more sentence:
  Epic names its own launcher, through Proton, as the way, and TGOS has not recorded a start through Heroic or legendary.
- **Rejected alternatives and why:** (1) Reading the Epic Games Launcher run through Wine or Proton on Linux: its files sit in a Wine
  prefix that can be anywhere (Steam's `compatdata`, Lutris, Bottles); guessing prefixes reads folders the player did not point to.
  It stays open (KI-70). (2) Lutris, GOG and the itch.io app: their files were not checked, and none of the listed games needs them yet.
  (3) Treating a game from Heroic like one from Epic's own launcher: Epic tested its launcher, and nobody recorded a start through
  Heroic, so the advice says that. (4) Writing the game names into the pre-check's `--json` file: that file is meant to be shared
  (physical-validation.md step 0), and the names say what a person plays.
- **Consequences:** `launcher_ids` is checked like `steam_appid` (`bench/gen_game_matrix.py --check`, `test_launcher_ids_are_checked`).
  The pre-check needs the folder `data` and PyYAML for the game part; without them it says so and checks the firmware as before.
- **Evidence:** E-101; [the second independent test's findings and their fixes](../evidence/games/prover-2/FIXES.md),
  [tests](../evidence/games/prover-2/unit-tests.txt); `tests/test_games_library.py`.

### D-047

**This PC's TPM and faulty TPM firmware are shown, not judged: no check and no verdict depends on them**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-102).
- **Context:** Activision names AMD fTPM firmware 3.\*.0.\* and Intel PTT 302.12/303.12 as needing a BIOS update for Call of Duty
  (`RIC-4`); AMD says that 3.\*.0.\* may fail attestation on Windows (PA-420). The Linux kernel 6.3 and 6.4 had its own limits for
  AMD fTPM firmware that stutters (PA-410). A player could not see which TPM their PC has, or whether its firmware is one of these.
  [anti-cheat-trust-gap.md](anti-cheat-trust-gap.md) item 6 planned this as a warning that would also prevent a `met`.
- **Decision:** `src/tgos/status/tpminfo.py` sends one TPM2_GetCapability for the fixed properties (maker, vendor string, firmware
  version), names the kind of TPM (AMD fTPM, Intel PTT, Pluton, a separate chip, virtual, software) and adds a note for each list
  entry that matches. `tgos status` prints it after the checks and adds a `tpm` block to `--json`; the dashboard shows it on the
  overview; `tools/check-windows-pc.py` prints it as INFO lines. It never changes a check, the verdict or an exit code. The list has
  only entries whose versions a primary source gives: AMD-FTPM-ATTEST and INTC-302-303 as warnings, AMD-FTPM-STUTTER (the kernel's
  limits, whose notation is unclear) as information.
- **Rejected alternatives and why:** (1) Making it part of the verdict, as item 6 planned: the verdict says whether the PC meets what
  EAC Linux v2 publishes, and that names no TPM firmware version. Activision's and AMD's lists are about Windows attestation; a `not_met`
  from them would claim a requirement that Epic did not set. The warning still tells the player. (2) A check row (WARN) in the policy
  engine: the checks belong to the verifier and policy work, and a WARN row changes the dashboard's counts; a separate block keeps the
  two apart. (3) `tpm2_getcap` from tpm2-tools: the Windows pre-check needs the same command without tpm2-tools, so one parser in
  Python serves both. (4) Flagging Infineon's ROCA firmware, TPM-Fail (Intel PTT, ST33) or faulTPM by version: no primary source gives
  their versions in the form the TPM reports, so a match could be wrong (KI-71). (5) A non-blocking read with a timeout: the kernel's
  poll and close wait for the command anyway; the read waits like the PCR reads of the same command.
- **Consequences:** `tgos status` sends one more TPM command; it reads no secret, needs no authorization (it cannot count towards a
  lockout) and creates no handle. Its output names the TPM's maker and firmware version, which are model-level facts, not identifiers.
- **Evidence:** E-102; [independent tester's report](../evidence/tpm/prover/REPORT.md), [fixes and sources](../evidence/tpm/FIXES.md),
  [tests](../evidence/tpm/unit-tests.txt); `tests/test_tpm_info.py`.

### D-048

**Known firmware flaws of the board and the TPM are shown, not judged: TGOS names only what a source states for that hardware**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-103).
- **Context:** Riot found in 2025 that the firmware of some ASUS, GIGABYTE, MSI and ASRock boards said that it protected memory
  against devices before the start but switched the IOMMU on too late (CERT VU#382314: CVE-2025-11901, -14302, -14303, -14304). Riot's
  Vanguard may ask for the BIOS update before VALORANT starts (`VAN-3`). The makers name chipsets, not boards or BIOS versions. KI-71
  listed three TPM flaws that TGOS did not detect: ROCA (Infineon, CVE-2017-15361), TPM-Fail (ST33, CVE-2019-16863; Intel PTT,
  CVE-2019-11090) and faulTPM (AMD fTPM, Zen 1 to 3). `TGOS-FW-1` asks for BIOS and TPM firmware to be checked against such lists.
- **Decision:** `src/tgos/status/boardinfo.py` reads the board's maker and model, the BIOS's version and date, the chipset (the Intel
  chipset's PCI id, else a chipset in the board's name) and the firmware's Kernel DMA Protection flag (ACPI DMAR or IVRS). It warns
  when the maker lists the chipset and the BIOS is dated before 2025: the flaw was found in 2025, so such a BIOS cannot have the fix. A
  newer BIOS gets an information note, because no list that TGOS uses says which versions have the fix. `tpminfo.py` adds ST's list of
  TPM-Fail firmware (warning) and a faulTPM note for an AMD fTPM on a processor the Linux kernel counts as Zen 1 to 3 (information);
  `ekroca.py` tests the RSA endorsement certificate of an Infineon TPM for ROCA's fingerprint (warning if found). `tgos status`, the
  dashboard and the Windows pre-check show all of it; none of it changes a check, the verdict or an exit code (as D-047).
- **Rejected alternatives and why:** (1) Comparing BIOS versions with a list: the makers published none in their advisories, and a
  version string means something else for each maker. (2) Trusting the Kernel DMA Protection flag: the flaw was firmware that set it
  without protecting the start; the flag is shown, never taken as proof. (3) A warning for every BIOS of a listed chipset: a BIOS from
  2026 most likely has the fix, and a warning would ask players to do what they did. (4) ROCA by Infineon's firmware version: no primary
  list of affected versions could be read (Microsoft's ADV170012 and Infineon's page need a browser), and a firmware update leaves the
  factory certificate's key as it was; the key itself is the exact test. (5) Reading the EK certificate with an owner or lockout-counted
  authorization: the read is made only when the index allows its own empty password and is exempt from the lockout counter
  (TPMA_NV_AUTHREAD and TPMA_NV_NO_DA), so a refusal can never count towards a lockout. (6) Detecting TPM-Fail on Intel PTT: Intel lists
  fixed versions of its Management Engine, not of the TPM's reported firmware, and no source maps one to the other. (Since
  E-238, [D-120](#d-120), the verifier refuses every elliptic-curve AK, the key that TPM-Fail would give away.) (7) Rejecting a ROCA
  key in the verifier: that belongs to the EK checks, which are being changed in parallel; it is proposed there. (Done in
  E-236, [D-118](#d-118).)
- **Consequences:** `tgos status` reads `/sys/class/dmi/id` (four values, never a serial number or UUID), the PCI ids of ISA bridges,
  the first bytes of the DMAR and IVRS tables, `/proc/cpuinfo`, and on an Infineon TPM up to 4 KB of its endorsement certificate, which
  is tested and never printed or kept. The Windows pre-check reads the same through the registry, `GetSystemFirmwareTable` and Windows'
  TPM Base Services. What is not covered is in KI-72.
- **Evidence:** E-103; [independent tester's report](../evidence/firmware-flaws/prover/REPORT.md), [fixes and sources](../evidence/firmware-flaws/FIXES.md),
  [tests](../evidence/firmware-flaws/unit-tests.txt); `tests/test_firmware_flaws.py`.

### D-049

**Vendors get short briefs; the long submission is their annex, and nothing is sent without a separate decision**

- **Status:** accepted (drafts). Sending needs a separate decision (D-018, KI-17). The licence it waited for was chosen on 2026-12-15 ([D-098](#d-098)).
- **Decided:** 2026-12-15.
- **Context:** [vendor-submission.md](vendor-submission.md) (2026-12-11) is a long technical document for Epic, with a short
  section for other vendors. Since then Fortnite became `fully_verified` (E-122), and an audit found faults in the released
  version (KI-47, KI-60 to KI-69). A vendor or publisher reading it first would meet 500 lines before the asks.
- **Decision:** three short briefs in [outreach/](outreach/README.md): Epic's EAC Linux v2 team, BattlEye with the publishers
  of BattlEye titles not open on Linux, and a generic one for other vendors and publishers. Each says what TGOS does by
  design, how a verifier can check a PC, what has been shown with its level and evidence, what is not shown with the known
  faults of the released version, and what we ask. None asks for an exception. vendor-submission.md stays the technical
  annex; its section 9 and question 3 were brought up to date. The facts keep their homes; the outreach README lists the
  ones to check again before sending.
- **Rejected alternatives and why:** rewriting vendor-submission.md into one document for all vendors (too long for a first
  contact, and most of it is Epic-specific); one brief only (BattlEye and the publishers ask different questions than Epic).
- **Consequences:** two places summarise the same results, so a change of state must be corrected in both (the README's
  table says which facts). An independent check of every claim against the evidence found 15 points before the drafts
  were committed; what was changed for each is in the [claim check](../evidence/outreach/claim-check-2026-12-15.md).
- **Evidence:** [outreach/](outreach/README.md); the claim check.

### D-055

**An AMD card that amdgpu would power down through ATPX on a desktop stays powered**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the screen of the development PC that never came back after the monitor was off, E-120,
  [record](../evidence/fixes/real-pc/display-wake/README.md)).
- **Context:** amdgpu powers a card down 5 s after the last monitor on it disconnects. With two display devices and an
  ATPX method in the BIOS it does that through ATPX, a laptop's power switch, and the kernel never asks whether the PC
  is a laptop. Some desktop BIOSes carry ATPX from a laptop design. On the Gigabyte Z890 EAGLE WIFI7, and on two ASUS
  Z890 boards upstream, the method aborts at an ACPI object that does not exist (AE_NOT_FOUND); at the next wake the
  card's link does not come back, and the screen stays dark until a restart (KI-80). Why the card does not answer was
  not shown. No kernel fix exists, and TGOS does not change the kernel or the
  initramfs ([D-002](#d-002)).
- **Decision:** a udev rule, `image/files/usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules`, runs
  `/usr/libexec/tgos/tgos-gpu-runtime-pm` when amdgpu takes a PCI display device (`bind`, and `add` at the coldplug
  after the initramfs). The program only reads. It answers yes when the PC is not portable (SMBIOS chassis type, ACPI
  profile, a system battery) and the kernel log says that amdgpu chose ATPX for this card. When the log does not say,
  it reads amdgpu's driver-wide line about ATPX; without that, it answers yes when the PC has exactly two display
  devices of the classes amdgpu counts, the card is not removable, and an ACPI table holds an ATPX method or the tables
  cannot be read. A way forced with `amdgpu.runpm=1` or `2` is left as the user set it. The rule then writes
  `on` to the card's `power/control`, which forbids runtime power management until the next start. The program writes
  its answer and reason to the kernel log.
- **Rejected alternatives and why:**
  1. `amdgpu.runpm=0` in the image's `kargs.d`: it switches runtime power management off for every AMD card, on
     laptops too, where ATPX or BOCO is how the chip is switched off and the battery needs it. It is also a kernel
     parameter of every TGOS PC, which K-6 and the measured command line would have to know.
  2. `amdgpu.runpm=1` (force BACO) in the image: the card stays a PowerXpress client, and vga_switcheroo still calls
     the broken ATPX method at every runtime suspend and resume (read in the kernel's source). Upstream #6221 says the
     card then comes back, with the ACPI errors at every power-down; it was never tried on this PC. It would also apply to
     laptops, where it replaces a way that works. The program leaves a forced way alone when a user chooses it.
  3. Telling owners to switch the processor's graphics off in the firmware: it is each person's own setting, costs Quick Sync
     and a second set of outputs, and was not tried.
  4. Keeping every desktop's AMD card powered: simpler and independent of the kernel's words, but it takes runtime power
     management from desktops where it works (a monitor on the processor's graphics, games offloaded to the card), and
     the fault of those cards (KI-81) was not seen on a TGOS PC. Left as an open decision.
  5. A kernel patch (a DMI quirk, or a check that ATPX's objects exist): TGOS uses Universal Blue's signed kernel
     ([D-002](#d-002)); this belongs upstream.
- **Consequences:** on an affected desktop the card stays powered while no monitor is connected to it (some watts more
  than a powered-down card, not measured). A start without a connected monitor gives the rule about 3.8 s (on this PC
  the real root's udev was up 1.2 s after amdgpu had started); a card that powered down before it cannot be saved, and
  the program then logs a warning instead of writing. Deciding before amdgpu's first power-down would need the
  initramfs or the kernel, which D-002 keeps unchanged. Anything that writes `auto` to the card's `power/control` later brings
  the fault back. If the kernel's words change, the program falls back to the ACPI tables, which errs towards keeping
  the card powered.
- **Evidence:** [record](../evidence/fixes/real-pc/display-wake/README.md);
  [tests/test_gpu_runtime_pm.py](../tests/test_gpu_runtime_pm.py);
  [image/files/usr/libexec/tgos/tgos-gpu-runtime-pm](../image/files/usr/libexec/tgos/tgos-gpu-runtime-pm).

### D-060

**A loaded update gets the kernel parameters of its `kargs.d` also on the `rpm-ostree` path**

- **Status:** accepted. It adds to [D-003](#d-003) and [D-036](#d-036) and changes neither.
- **Decided:** 2026-12-15 (E-130).
- **Context:** a TGOS image carries the kernel parameters of Protected Gaming Mode in `/usr/lib/bootc/kargs.d`.
  `bootc upgrade` compares that folder of the running version with the new version's and applies the difference to the new
  boot entry. A PC with local rpm-ostree changes (a package from `rpm-ostree install`, an initramfs that
  `ujust setup-luks-tpm-unlock` rebuilt) cannot use bootc, and the daily update (`uupd` 1.5.9) runs `rpm-ostree upgrade`
  there, which copies the parameters of the next start as they are. A version that adds, changes or drops a protected
  parameter then starts without that change, and the verdict fails until the user runs `ujust tgos-restore-parameters` and
  restarts (KI-08). The first real PC is on this path (E-069).
- **Decision:** `/usr/libexec/tgos/tgos-update-kargs`, run by drop-ins of `uupd.service` and `uupd-manual.service`
  (`30-tgos-update-kargs.conf`, read after D-036's `20-tgos-failed-updates.conf`), each with its own note. Before the update
  it notes which deployment starts next and which kargs.d its parameters follow: its own if it is the running version, the
  running version with other parameters, or an update that the program already put right in this start; the running
  version's if it is an update loaded by hand with rpm-ostree; none if the running version is not the next start. After the
  update, and only if this run loaded a new version of the same OS for the next start, it computes bootc 1.17.1's difference
  (`compute_apply_kargs_diff`) between the noted kargs.d and the new one and applies it to the loaded update with
  `rpm-ostree kargs --unchanged-exit-77 --append-if-missing=... --delete-if-present=...`. Where bootc did it already,
  rpm-ostree changes nothing. While another rpm-ostree command is at work it tries again for 50 s; after that, and after any
  other failure, the journal has the exact command to run before the restart. It never fails the update, never changes the
  running version, does nothing while the PC shuts down, and refuses a kargs.d word that is not a plain parameter. The image
  build stops if the program cannot read the image's own kargs.d.
- **Rejected alternatives and why:** (1) A service at the start that compares the running parameters with the running
  image's kargs.d and puts them right: the change needs another restart, and the new version's first start runs without the
  parameter anyway; `ujust tgos-restore-parameters` already does that by hand. (2) Appending the whole new kargs.d with
  `--append-if-missing`: a dropped or changed parameter would stay (an `lsm=` with a new list would be there twice), and a
  parameter that the user removed would come back, which bootc does not do. (3) Comparing with the running version's kargs.d
  instead of a note made before the update: after two updates without a restart in between, the second difference is wrong
  (found by the review). (4) A `.path` unit on the loaded update or a separate service started with `--no-block`: it would
  also act on updates loaded by hand with other parameters in mind, and it is not ordered with D-036's removal of a failed
  version. (5) `bootc upgrade` on these PCs: bootc refuses a deployment with local rpm-ostree changes. (6) `rpm-ostree kargs
  --append` and `--delete`: they fail when the word is already there or already gone; the `-if-` forms can be repeated.
- **Consequences:** only the two updaters are covered. An update typed by hand (`sudo rpm-ostree upgrade`) and an update
  cut short by a shutdown keep the parameters that rpm-ostree copied; `tgos status` names a missing one after the restart, as
  before. Small differences from bootc: rpm-ostree compares whole words on the boot entry, so a parameter that the user wrote
  with `-` where the kargs.d has `_` is not taken for the same; of a doubled word one copy goes, not all; an image without
  kargs.d keeps the parameters as they are, while bootc adds the old kargs.d's words again; when the running version is not
  the next start, nothing is changed, while bootc still uses the running version's kargs.d. The drop-ins give each stop
  command 600 s instead of D-036's 180 s, so a shutdown that starts while the program changes the parameters can wait that
  long. Not shown with the real rpm-ostree, in a VM or on a PC (UNIT only). *Later, 2026-12-16:* run once with the real rpm-ostree in
  a lab VM (E-242, VIRTUAL, [record](../evidence/fixes/import-credentials/vm-e242/README.md)): uupd loaded a version whose kargs.d adds a word, the word reached the new
  protected entry and the next start, and the program then logged a false "went away" error (KI-165); `tgos status` was not run after it.
  *Later (E-503):* "at work" also means a program that holds ostree's lock ([KI-283](known-issues.md)). Before each further try the list is read again: `rpm-ostree
  kargs` changes whatever starts next, and another program may have loaded another version in those 10 s (UNIT). Added on 2026-12-15 (E-133): a parameter of
  `data/protected-kargs.conf` that the new version no longer names stays on the boot entry, unlike with bootc, and the journal
  says so; it goes only when the new version gives it another value (a new `lsm=` list). `image/build/rollback-check.py` stops
  the build for a program that may take a protected parameter away, and it lets this one pass for that reason (`KNOWN_WORDS`).
  The first version of this program had no such rule, and every dev build stopped there.
- **Evidence:** E-130, [record](../evidence/fixes/update-kargs/README.md); `tests/test_update_kargs.py`;
  [upstream-source.txt](../evidence/fixes/update-kargs/upstream-source.txt).

### D-061

**At a shutdown during an update, the check for failed versions waits for rpm-ostree's service**

- **Status:** accepted. It adds to [D-036](#d-036).
- **Decided:** 2026-12-15 (E-132).
- **Context:** when the PC shuts down while the daily update or the updater app runs, systemd stops the updater and its
  `rpm-ostree upgrade`. rpm-ostree's service goes on loading the update without its client: it cancels a transaction only if the
  client went away before it started. `tgos-failed-updates after` runs in the updater's stop. It asked once what was loaded, found
  nothing yet, and ended. The service could then finish loading a version that failed here. ostree writes a loaded update into the
  boot menu last, after the updater's stop (through `basic.target`), so that version started once more, and greenboot took it back
  again. rpm-ostree's service has no ordering against the updater, so at a shutdown it could also be stopped before the check
  could ask it (read in the units and the source, [shutdown-source.txt](../evidence/fixes/failed-updates/shutdown-source.txt)).
- **Decision:** the updaters' drop-ins (`20-tgos-failed-updates.conf`) add `After=rpm-ostreed.service`, so at a shutdown
  rpm-ostree's service stops only after the check. When the PC shuts down (`systemctl is-system-running` says `stopping`),
  `after` first waits while rpm-ostree's status names an active transaction, up to 120 s. Then it checks what is loaded and removes
  a listed version as before. If the service cannot be asked during a shutdown, the journal says that a listed version may start
  once more. Without a shutdown nothing changes: the updater waited for its own update, and a command that is still at work belongs
  to someone else.
- **Rejected alternatives and why:**
  1. `rpm-ostree cancel` at a shutdown: shutdowns get quicker, but an update that was nearly loaded is lost too, and it also cancels
     a command the user started.
  2. Locking the loaded update's finalization with `ostree admin lock-finalization`, which needs no service: to know whether the
     loaded update is a listed version, the program needs its image digest. That comes from rpm-ostree's or bootc's status, so a
     second way to read it would be needed. Locking every update loaded during this run would also drop a good update whenever a
     shutdown comes while uupd still updates Flatpaks.
  3. Waiting without a limit: a slow download would hold the shutdown up for as long as it runs.
- **Consequences:** a shutdown that comes while rpm-ostree is at work can take up to 120 s longer, plus one question to rpm-ostree
  (at most 30 s). *Corrected on 2026-12-15 (final review B-6, UNIT with a fake clock):* the wait can last up to
  about 165 s, and about 285 s with the removal; still within `TimeoutStopSec=600`. *Later (E-503):* up to about 530 s,
  because the removal itself is tried again for up to 180 s ([KI-283](known-issues.md)); D-060's limit of 600 s per command still holds it (UNIT with a fake clock). That happens only when this PC has a failed version on its list; one that is listed only because it is older than the running one ([D-304](#d-304)) does not count. The wait is for any transaction, also one that
  the user started, because the program cannot tell them apart. D-060's drop-in (`30-`, read after this one) sets 600 s per stop
  command, more than the `20-` drop-in's 180 s.
  Still open: on the bootc path, `bootc upgrade` runs inside the updater and needs no service. rpm-ostree's service ends 60 s
  after its last use, and starting it during a shutdown may be refused (not read). A listed version that bootc loaded right
  before a shutdown can then still start once. *Closed in code on 2026-12-15 by [D-086](#d-086) (E-173, UNIT only, [UNTESTED] at a
  real shutdown): systemd refuses that start (inferred from its source); `after` then asks bootc and locks the loaded deployment's
  finalization, alternative 2 below with bootc's status as the second way to read the digest.* A wait longer than 120 s is not covered. UNIT only: the order at a shutdown
  was read in the units and not seen in a VM. *Later, 2026-12-15:* at a real shutdown in a VM (VIRTUAL, case 7 of E-170's lab run,
  [record](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15)) the updater's stop came before ostree's finalization and the lock held, but greenboot
  then made the kept-out version the next start ([KI-116](known-issues.md), open): the gap is not closed. The wait on the
  rpm-ostree path is still not seen. *Later (E-201, VIRTUAL, [record](../evidence/fixes/updates-back/e201/README.md)):* with D-089 on `dev` the same case passed; the
  older version still ran after one more restart. 0.1.8 keeps the gap; on the rpm-ostree path it was seen in a VM (E-202, [record](../evidence/fixes/rpmostree-shutdown/README.md)).
- **Evidence:** E-132, [record](../evidence/fixes/failed-updates/README.md),
  [shutdown-source.txt](../evidence/fixes/failed-updates/shutdown-source.txt); `tests/test_failed_updates.py`.

### D-062

**One desktop notice at the login when this start does not meet the anti-cheat requirements**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-135).
- **Context:** whether a PC meets the requirements was shown only by `tgos status` and the TGOS Security Dashboard. A new player is
  not told that either exists: after the first login Bazzite's welcome window and Steam come up. A PC whose firmware has the IOMMU
  or Secure Boot off is `NOT_MET`, and the first sign is a game with Easy Anti-Cheat that does not start
  ([newcomer's reading](../evidence/fixes/first-boot/README.md), row 7).
- **Decision:** an XDG autostart entry, `/etc/xdg/autostart/org.tgos.LoginNotice.desktop`, runs `tgos-dashboard --login-notice`
  at the login. It waits up to 180 s for the result that `tgos-status.service` writes for this start (`/run/tgos/status.json`,
  root's only, `meta.boot_id` of this start) and shows one notice through the desktop's notification service if the verdict is
  `not_met`: the failed checks by name, or in General mode, which never meets them, that a restart brings Protected Gaming Mode
  back. A click on it (and its button, where the desktop shows one) opens the dashboard for 30 minutes. Nothing is shown for
  `met` and `met_on_virtual_tpm`, or when no trusted result of this start comes; a VM whose checks fail gets the notice like a PC.
  One notice per start and login (a mark in `$XDG_RUNTIME_DIR`). If the desktop's notification service does not answer yet, it
  asks again for a minute; if it never answers, the mark goes, and the next login tries again.
- **Rejected alternatives and why:**
  1. Opening the dashboard at every login: a window nobody asked for, also when everything is met.
  2. A notice from the root service itself: a system service has no desktop session to show it in.
  3. `notify-send`: it is not certain to be in the image; the dashboard already needs PyGObject, which talks to the same service.
  4. A notice also for `met_on_virtual_tpm`: VMs are the lab's, and their result is never `met` on purpose (KI-42).
- **Consequences:** a player in General mode sees the notice at every login of that start, also when they chose General on
  purpose. After 30 minutes a click on a notice that the desktop keeps in its history does nothing. A user switches it off in the desktop's autostart settings, or with a file of their own of the same name in
  `~/.config/autostart` that says `Hidden=true`. It measures nothing and changes nothing; it repeats the root service's result.
  UNIT only: the notification service of KDE Plasma was replaced by a stand-in in the tests, so how Plasma shows the notice and
  its actions is **[UNTESTED]**.
- **Evidence:** E-135; `src/tgos/dashboard/notice.py`, `tests/test_login_notice.py`.

### D-056

**The health of SATA disks is read once at each start of Protected Gaming Mode, before the capability lock**

- **Status:** accepted.
- **Decided:** 2026-12-15 (KI-34, after the development PC's journal showed udisks failing every 10 minutes and smartd
  skipping its SATA disk in Protected Gaming Mode, E-121).
- **Context:** a SATA disk's health (SMART) is read with raw ATA commands, which the kernel allows only with
  `CAP_SYS_RAWIO`. Protected Gaming Mode removes that capability from every process for the whole start, so that no
  process can change an IOMMU group's domain type ([D-015](#d-015), INV-13). Without SMART, a failing SATA disk gives no
  warning. NVMe disks are not affected. The kernel offers no intended other way to a SATA disk's health: SCSI LOG SENSE,
  which an unprivileged reader may send, is not translated for ATA disks, and `drivetemp` gives only the temperature.
  (THEORETICAL, read in Linux v7.3.5, not tried: ATA_12 pass-through shares opcode 0xa1 with GPCMD_BLANK, which
  `scsi_cmd_allowed()` lets a process that opened the disk for writing send without `CAP_SYS_RAWIO`. That alias is no way
  for TGOS to build on.)
- **Decision:** `tgos-disk-health.service` runs right after the switch to the real root, ordered before
  `tgos-protected-hardening.service`, only on protected boots. It runs `smartctl --json -H -A -l error` (read
  commands only) for every whole disk that the kernel's ATA layer drives (not USB, not NVMe, not SAS), at most 8 s each
  and 12 s in all; a `smartctl` that has not ended by then is killed and not waited for. It writes
  `/run/tgos-disk-health/disk-health.json` without serial numbers, before the first disk and after each one, and names a
  failing or suspect disk in the journal. Its only capability is `CAP_SYS_RAWIO`, with which it could send any ATA
  command, writes included, to the `sd` disks it may open; `/sys` is read-only for it, so it cannot change an IOMMU
  group's type even before the drop; it has no network, and it may write only its own directory, not `/run/tgos`, where
  the lock writes its results. A manual start is refused, and without the capability it changes nothing. The user unit
  `tgos-disk-health-notify.service` shows a desktop notification for each failing or suspect disk at the login.
- **Rejected alternatives and why:**
  1. A daemon that keeps `CAP_SYS_RAWIO` after the drop, sandboxed, with PM-2 allowing it: a living holder of the
     capability is exactly what INV-13 forbids, and a remote verifier could not tell it from any other holder.
  2. Leaving it to General mode: a player who stays in Protected Gaming Mode would never be warned.
  3. `drivetemp` (the kernel's SATA temperature sensor): temperature is not health.
  4. Running the check later in parallel and letting the hardening unit wait for it: more moving parts for the same
     result, and the lock would start later.
- **Consequences:** the health is read once per start, not watched while the PC runs. A disk that is asleep at the
  start is woken by the reads. Each start of Protected Gaming Mode takes longer by the time the reads take (not
  measured), at most about 12.5 s when disks do not answer: the program bounds itself, and the unit does not wait for a
  left-behind `smartctl` (`KillMode=process`). Such a `smartctl`, stuck in the kernel on a disk that does not answer
  (smartctl's own command timeout is 60 s), still holds the capability at the drop: it is recorded as a holder and PM-2
  fails until it ends (fails closed, INV-13). A disk that did not answer is shown as a warning. USB disks are not read
  (their bridges vary). udisks still logs its failures every 10 minutes.
- **Later:** since [D-129](#d-129) (E-264, `dev`) TGOS's initramfs takes the capability from PID 1's bounding set before
  udev, so no process in the real root has it. The initramfs then reads the SATA disks itself just before
  (`tgos-initrd-smart.service` in `99tgos-pin`, the same command, limits and sandbox), and `tgos-disk-health` in the real
  root judges its answers into the same result file. A `smartctl` left behind is then seen by the deployment's
  measurement (the start is measured as unpinned) instead of PM-2. **[UNTESTED]** at a real start.
- **Evidence:** [image/files/usr/libexec/tgos/tgos-disk-health](../image/files/usr/libexec/tgos/tgos-disk-health),
  [tests/test_disk_health.py](../tests/test_disk_health.py); E-124, [record](../evidence/fixes/disk-health/README.md)
  with the independent review. Not yet seen at a real start.

### D-057

**Game controller input counts as desktop activity, through a small user service, not KWin's own plugin**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the everyday-hardware sweep of the development PC, E-127), changed the same day after its independent review.
- **Context:** Plasma's screen lock, dimming, display-off and sleep follow the session's idle time, which KWin resets only
  for input that libinput handles: keyboards, mice, touch. Game controllers are not among them (KDE bug 328987, since
  2013). KWin's `gamecontroller` plugin resets the idle time for every controller event, but it also moves the pointer and
  types keys with the controller when no program holds it. It is off by default in 6.6, was on in 6.7.0 only, and is off
  again from 6.7.1 (KWin MR 9424, which names a hotplug race). The base of 0.1.7 has Plasma 6.8.3 with the plugin off
  (PHYSICAL, E-127); the base pinned for 0.1.8 has 6.8.4, off by default too. Other programs often hold the screen awake:
  Steam, while it runs, for about 30 s after controller or mouse activity it sees (Valve in steam-for-linux issue 5607),
  Heroic and, by default, Lutris for the whole game, and many SDL games. Left out are games started without those (Wine,
  Proton or umu directly, some launchers, emulators), controllers that Steam does not see, and people who turned those
  options off. How many people that is was not measured.
- **Decision:** the user unit `tgos-controller-activity.service` (static, linked into `graphical-session.target.wants` by the
  build) runs `/usr/libexec/tgos/tgos-controller-activity`. Every 3 s it looks at the event devices. It reads one only if
  udev marks it `ID_INPUT_JOYSTICK=1` and not as a keyboard, mouse, touchpad, touch screen, tablet, pointing stick, switch or
  accelerometer, and the kernel's capabilities (sysfs, which has no side effects to read) show a joystick or gamepad button,
  a d-pad button, an extra trigger button or a main axis (`ABS_X`, `ABS_Y`, `ABS_Z`, throttle, rudder, wheel, gas, brake),
  no letter keys and no `REL_X`/`REL_Y`. It does not open a device bound to the HID drivers `hid-steam` or `wiimote`, which
  change the device when the node is opened (hid-steam takes the 2015 Steam Controller out of its mouse and keyboard mode;
  hid-wiimote turns on a Wii Remote's IR camera, accelerometer and extensions; read in Linux's source). It opens the rest
  read-only and without `EVIOCGRAB`, then checks on the open file that it is the node it looked at (device number and inode)
  and asks the kernel's capabilities again with `EVIOCGBIT`; a mismatch closes it. A button press, a d-pad press (a hat code
  with the range -1..1), or an axis moved by at least a twentieth of its range (and at least twice its fuzz and its flat
  zone) from the last position that counted is activity; releases, autorepeat and jitter are not, and hat codes with a wider
  range (trackpads, analog triggers and sensors of some drivers) are measured like any axis. The first report of an axis that
  stood at 0 when the device was opened only says where it rests (since E-725, [KI-413](known-issues.md)). On activity it calls
  `org.freedesktop.ScreenSaver.SimulateUserActivity` on the session bus with `/usr/bin/busctl`, at most once every 5 s, and
  once more at the end of those 5 s if there was activity in between. In Plasma 6.8 KWin serves that interface, and the call
  restarts every idle detector of the session through `input()->simulateUserActivity()`, the call KWin's plugin makes
  (THEORETICAL, KWin's and kscreenlocker's source, branch Plasma/6.8; PHYSICAL for KWin's idle notifications on the
  development PC). A node is known by device number and inode, so a keyboard unplugged and a controller plugged in on the
  same `eventN` between two scans are told apart (PHYSICAL: a reused node gets a new inode); a device that is not a
  controller is looked at again at every scan, so stale udev data cannot hide one for good. A device whose ACL is gone
  (another user took the seat) is closed. One device is read at most 16 x 64 events per step. Error text from the bus and
  device names reach the journal as one printable line. The unit has `NoNewPrivileges`, `RestrictAddressFamilies=AF_UNIX`,
  `LockPersonality`, `RestrictRealtime`, `SystemCallArchitectures=native`, `RestrictNamespaces`, `MemoryDenyWriteExecute`,
  `SystemCallFilter=@system-service` (with `EPERM`), `RestrictSUIDSGID`, `UMask=0077`, `CPUQuota=20%`, `TasksMax=8` and
  `MemoryMax=96M` (all in effect in a systemd 262 user manager on the development PC: seccomp mode 2, no new privileges).
- **Rejected alternatives and why:**
  1. Turning KWin's plugin on in `/etc/xdg/kwinrc` (`[Plugins] gamecontrollerEnabled=true`): it brings back the 6.7.0
     complaint (sticks move the pointer, Start opens the menu when no game holds the controller), the hotplug race KWin named,
     a racing wheel's gas pedal that drags the pointer to the screen's edge (bug 328987, comment 83), and every small
     joystick movement counting as activity (comment 88).
  2. An opt-in tweak ([D-050](#d-050)): D-050 is for fixes that take something away. This one takes nothing from a person
     who does not play with a controller; for one who does, a bumped controller counts like a bumped mouse. People who would
     need the opt-in are the ones who do not know the cause.
  3. Holding an idle inhibitor (`org.freedesktop.ScreenSaver.Inhibit`) while a controller is in use: it would need its own
     timeout and keep the screen on after the game ends; activity is what a mouse gives, and what KWin's plugin gives.
  4. Doing nothing and relying on Steam, Heroic, Lutris and the games: the cases listed in the context stay affected.
  5. Packaging [joystickwake](https://codeberg.org/forestix/joystickwake) (MIT, version 1.0 of August 2026, named in bug
     328987, comment 87): the same approach (udev's `ID_INPUT_JOYSTICK`, then `SimulateUserActivity` and other wake commands,
     and an idle inhibition), which supports this design. It is not in the base, needs `pyudev` (and `dbus-fast` and `Xlib`
     for some of its ways), and counts every event of a controller, jitter included (read in its source, 2026-12-15). A
     helper of about 390 lines with no new packages, the checks above and a jitter threshold was preferred.
- **Security:** the service reads only devices that systemd's `uaccess` rule already lets the person at the screen read
  (game controllers), never one that udev or the kernel's capabilities show as a keyboard or a pointer, writes nothing to any
  device, keeps and logs nothing of the input (only the name of a controller it watches), and has no network. Opening a node
  can make a kernel driver change the device; the two drivers known to do so are left alone, and other drivers' open
  functions were not all read. It adds no reach that the user's own programs do not have: any of them could open the same
  controllers, or reset the idle time through D-Bus. A program that makes a fake controller through `/dev/uinput` can keep the
  session awake, as a fake mouse can.
- **Consequences:** a controller that is bumped wakes the screen, as a mouse does. A stick or trigger held perfectly still
  sends no events and is no activity (as in KWin's plugin). A new controller is seen up to about 6 s after it appears (the
  3 s scan, and one more if its ACL comes after udev's data). No controller of those two drivers gets anything from it: the
  2015 Steam Controller, the Steam Deck's controls, a newer Valve controller that this kernel's hid-steam knows (what its
  open does to it was not read), Wii Remotes, the Wii U Pro Controller and the Wii Balance Board.
  Where org.freedesktop.ScreenSaver is missing, the service logs one warning and keeps trying every 5 s while a controller is
  used. The way back for one person: `systemctl --user mask --now tgos-controller-activity.service`. If KDE separates
  activity counting from the pointer emulation and turns it on by default (as proposed in bug 328987, comment 88; the bug is
  closed as fixed in 6.6.0 "when using the 'allow using as pointer and keyboard' setting"), this service should go.
- **Evidence:** [image/files/usr/libexec/tgos/tgos-controller-activity](../image/files/usr/libexec/tgos/tgos-controller-activity),
  [tests/test_controller_activity.py](../tests/test_controller_activity.py), [on-the-pc.txt](../evidence/fixes/controller-activity/on-the-pc.txt)
  (PHYSICAL with a made-up controller), E-127, [the review](../evidence/fixes/controller-activity/README.md). Not yet seen with a real
  controller, nor started by the image.

### D-050

**A fix that gives something up is an opt-in file in the person's settings, not a default of the image**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the work on everyday annoyances; [E-110](../DEVELOPMENT.md)).
- **Context:** Five everyday fixes became image defaults ([E-086](../DEVELOPMENT.md)): each costs little and helps nearly everybody who has the complaint. Three more do not fit that: a Bluetooth headset that stays in
  music quality loses its own microphone; sound devices that never sleep use more power and stay busy; a software cursor may use more power and helps only some graphics cards.
- **Decision:** those three are files that `ujust tgos-tweaks NAME on` writes into the person's own settings folder (`$XDG_CONFIG_HOME` or `~/.config`), and `off` removes. The helper writes no file below `/usr` or `/etc`, asks for
  no password, starts no program, removes only a file whose whole text is its own, and refuses a link (also as a folder above the file; the settings folder itself may be one), an edited file and anything that is not a plain file. The recipe refuses to run as root. A default is for a complaint where the cost is small and the same for everybody.
- **Rejected alternatives and why:** (1) Defaults in the image, with a note on how to turn them off: the headset's microphone is what many people buy a headset for, and the cursor file helps only a few cards. (2) A `ujust` recipe that writes below
  `/etc` with `pkexec`: it would change the system for a trade-off of one person, and it would be a file that an image update has to carry. (3) Only a paragraph of instructions: the files are short, and people copy them wrongly
  (WirePlumber changed its file format between 0.4 and 0.5).
- **Consequences:** The files live in the person's home, so a new image changes nothing there (KI-75). Whether they help on a PC is [UNTESTED]. (Since E-291: the base's WirePlumber reads its two files; KWin has not been tried.)
- **Evidence:** [docs/linux-annoyances.md](linux-annoyances.md), `tests/test_everyday_tweaks.py`, [record](../evidence/fixes/everyday-tweaks/README.md).

### D-065

**A release candidate is pinned on a branch `release/...` and built there, not as a build of `dev`**

- **Status:** accepted. It adds to [D-013](#d-013) and changes nothing that a PC receives.
- **Decided:** 2026-12-15, during the 0.1.8 work, after the release run had to wait for a passing GitHub build.
- **Context:** before the lab's release run, the commit to be released needs a GitHub build of both images that passes every
  check of the image build (step 7 of the 0.1.8 hand-off file, deleted at the release). Only pushes to `dev` built a commit of `dev`, and a newer push to `dev`
  cancels the running dev build (one group, D-013). On 2026-12-15 several lines of work merged into `dev` within minutes, and most
  dev builds of that day were cancelled: those of `c8e5306`, `9f72edd` and `a0a9663` before either image was built, that of
  `38401b7` after one image, those of `da185ea` and `c710df5` after both images, while publishing. Merges into `dev` had to be
  held still for a quarter of an hour before the build jobs of `da185ea` could pass.
- **Decision:** the candidate is pinned as a branch `release/...` (for example `release/0.1.8-candidate-2`) at the chosen commit
  of `dev`. A push to such a branch starts `.github/workflows/image-check.yml`: both images built with every check, with the
  build id of a release (`DEV=0`), read access only, no secret, nothing uploaded, in a group of its own for each branch. A push
  to `dev` cannot cancel it.
- **Rejected alternatives and why:**
  1. Holding merges into `dev` while the candidate's dev build runs: it worked once, but it stops all other work on the image for 30 to
     45 minutes per candidate, and one forgotten merge starts the wait again.
  2. A dev build that a newer push does not cancel: the dev builds publish `tgos-dev:latest`, and an older build that ends last
     would publish an older image as the latest.
  3. "Run workflow" by hand without a version on the candidate branch (`image.yml`, a trial build): it also builds without
     uploading, but someone has to start it, and it shares its group with the tag builds, so a trial build of a candidate can
     hold a release up.
  4. Adding the branches to `image.yml`'s push trigger: that workflow can write packages and holds the signing key in two jobs;
     a build that needs neither stays in the workflow that has neither.
- **Consequences:** a commit pinned this way must contain the trigger, so this works for commits of `dev` after it was merged.
  A candidate branch is built as the tag will be, which a dev build is not (its build id names the commit). The branch's build
  is the record of step 7; the lab's release run (step 8) builds the images again and does not need GitHub's images.
- **Evidence:** `.github/workflows/image-check.yml`, `tests/test_update_source.py`
  (`test_a_release_branch_is_built_like_the_tag_and_no_push_to_dev_cancels_it`),
  [build-and-test.md](build-and-test.md#what-starts-what); the cancelled runs are listed on GitHub under the workflow "TGOS image".
### D-066

**A CA restricted to `2.23.133.8.12` may issue EK certificates, but only under Intel's On-Die CA**

- **Status:** accepted. It narrows the EKU chaining of [D-042](#d-042) (amendment RE-1) for one purpose.
- **Decided:** 2026-12-15 (E-141), after the PHYSICAL check of candidate 2 (E-140).
- **Context:** EKU chaining refused every CA whose extended key usage names neither `tcg-kp-EKCertificate` nor
  `anyExtendedKeyUsage`. The development PC's Intel PTT sends three on-die CAs (ROM CA, Kernel CA, PTT CA) that carry only
  `2.23.133.8.12`; the PTT CA issues the EK certificates. With the rule, that PC got `not_met` (KI-90). The meaning of
  `2.23.133.8.12` is not in TCG's public OID registry (revision 0.74), and nothing else was found.
- **Decision:** `2.23.133.8.12` counts as a purpose that may issue EK certificates when the chain ends at one of the keys
  of Intel's On-Die CA hierarchy that `data/tpm-roots/physical/intel` holds (`INTEL_ON_DIE_ANCHOR_KEYS` in
  `src/tgos/tpm/ekcert.py`: the root and the CSME and OSSE CA2 intermediates, by the SHA-256 of their public keys). Under
  any other anchor a CA restricted to it is refused, with a problem that names it. Every other purpose stays refused.
- **Rejected alternatives and why:**
  1. Accept `2.23.133.8.12` under every anchor: its meaning is not published, and another hierarchy may use it for a key
     that whoever runs the firmware controls (the case RE-1 closed for DICE).
  2. Accept every purpose in TCG's key-purpose arc `2.23.133.8`: that arc also holds the AIK and the platform certificate
     purposes, which do not issue EK certificates.
  3. Judge only the stored CAs and trust the CAs from the TPM by their place in the chain: the TPM's chain is untrusted
     path material (INV-21), and the DICE attack sends its ECA the same way.
  4. Drop EKU chaining again: it closed a high finding (RE-1).
  5. Bind by the anchor's name or by the file's folder: the key is what signs; a name can be repeated by another anchor that
     an operator adds.
- **Consequences:** the development PC's chain is expected to pass again (PHYSICAL re-check open). An Intel PTT of another
  generation whose on-die CAs carry another purpose, or that ends at a new Intel anchor (a CA3), is refused until the table
  or the purpose list is extended, with a test: `not_met`, never a false `met`. A key of the table that Intel lost control of
  would let its holder issue EK certificates under this purpose, as it could already through a CA with no EKU.
  A CA that names `2.23.133.8.12` and another purpose (a DICE one, say) is accepted under Intel's On-Die CA too: CSME runs
  only layers that Intel signed. The OSSE CA2 intermediate is in the table although no chain through it was seen: it is
  Intel's On-Die hierarchy as well, and leaving it out would refuse a PTT behind it, as 0.1.7 did not (the reviewer
  suggested leaving it out until one is seen; kept for that reason). Accepted residual (THEORETICAL, as in 0.1.7): TGOS
  does not read the CSME security version in the on-die CAs' names ("SVN 01"). Intel recovers from a leaked CSME key by
  raising it, so a chain from a known-compromised version would still pass; no ODCA platform is known to be affected.
- **Review:** the security audit, adversarially, at `40c0e2c`: good, no blocking finding; the three remarks above.
- **Evidence:** [record](../evidence/fixes/ki90/README.md), [the PHYSICAL check](../evidence/physical/ek-rules-2026-12-15.md);
  `tests/test_audit_ekcert.py`, section KI-90.
### D-063

**From stock Bazzite to TGOS: a program of its own writes TGOS's update rule, then `bootc switch`**

- **Status:** accepted. **[UNTESTED]** on a PC and in a VM.
- **Decided:** 2026-12-15 (E-136).
- **Context:** the installer ISO is not published ([D-027](#d-027); *later:* the ISO of 0.1.8 is, since 2026-12-16, [D-100](#d-100)), so a player cannot install TGOS
  ([newcomer's reading](../evidence/fixes/first-boot/README.md), row 1). A PC with Bazzite's KDE desktop has the same boot chain
  and kernel key as TGOS. `bootc switch` applies a new image's kargs.d (D-027), and TGOS writes its General entries, its key file
  (since 0.1.8) and its update rule at every start. But Bazzite's `/etc/containers/policy.json` accepts any image from a registry it has no rule
  for, so a plain `bootc switch --enforce-container-sigpolicy` to TGOS's address would check no signature, as the first switch of
  a PC with 0.1.5 did (KI-11).
- **Decision:** [tools/switch-from-bazzite.py](../tools/switch-from-bazzite.py), run once with sudo on the Bazzite PC. It looks
  first and stops for what `bootc switch` or TGOS cannot follow: another variant than `bazzite` or `bazzite-nvidia-open`, a
  Bazzite on a newer Fedora than the published TGOS or versions it cannot compare, a PC that follows TGOS already, a
  `/etc/containers/policy.json` that is missing, not valid or accepts every image by default (bootc's
  `--enforce-container-sigpolicy` refuses only such a default). It names local rpm-ostree changes of the running deployment and
  of one loaded for the next start, which the switch does not take along, as `ujust tgos-updates` does. After a yes it writes
  TGOS's rule, its two public keys and the signature store into `/etc`, the same as the image has them (tests compare them), and
  then runs `bootc switch --enforce-container-sigpolicy` with `CONTAINERS_POLICY_JSON` set to the file in `/etc`, its output on
  the terminal and without a time limit. The file carries the keys itself, so a player needs nothing else of the project.
- **Rejected alternatives and why:**
  1. A `ujust` recipe: recipes come with the image, and a Bazzite PC does not have TGOS's yet.
  2. Only the `bootc switch` command in the guide: the first download would be accepted without a signature.
  3. `rpm-ostree rebase`: it does not apply kargs.d (D-027).
  4. Stopping for local rpm-ostree changes until the player runs `rpm-ostree reset`: `bootc switch` does not refuse them, it
     writes a new origin with only the image (read in bootc's source, `main`, 2026-12-15; only `bootc upgrade` refuses), and a
     reset needs a restart in between. The first version of the program stopped there, for a reason that was wrong; the
     review found it.
  5. Leaving the policy file to bootc's own search: bootc's container library reads a `policy.json` in root's home before
     `/etc`, so a file there would decide instead of the rule just written (the image's `ujust tgos-updates` sets
     `CONTAINERS_POLICY_JSON` for the same reason).
- **Consequences:** the trust in the first download moves from GitHub's HTTPS for the image to GitHub's HTTPS for this file:
  whoever can change the file can change the keys in it. Local rpm-ostree changes stay behind; a TPM disk unlock set up with
  `ujust setup-luks-tpm-unlock` is one of them **[UNTESTED]**. What bootc does on Bazzite's own (older) version of it was read
  in bootc's current source, not seen. The ISO's extra steps are not done: the clock with Windows, the rule that
  every administrator needs a password (only a warning here), the page about the blue screen. A player's own kernel parameters
  stay, also Epic's four from its guide; given twice with TGOS's, they still give `met` (seen with the policy engine on the
  genuine boot log, E-136).
- **Evidence:** E-136; `tests/test_switch_from_bazzite.py`; the review's planted faults
  ([log](../evidence/fixes/first-boot/switch-mutants.txt)).

### D-070

**Plain `http://` to a loopback verifier only when root or the agent's own user owns the answering socket**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-15 (E-151, audit finding L-1).
- **Context:** the agent took plain `http://` to a loopback address as safe. Any process of any user can listen on a
  loopback port from `net.ipv4.ip_unprivileged_port_start` (1024) up, the development verifier's 8080 included, and the
  user of the active session may start `tgos-attest.service` without a password. The root agent sent the EK, its
  certificate, the AK and the event log to that listener before any signature was checked, and the TPM quoted a session
  the listener chose ([KI-97](known-issues.md)). The flows that must keep working: the lab's verifier
  (`lab/verifier-start.sh`, a root unit on `127.0.0.1:8080`, reached by guests at `http://10.0.2.2:8080` with
  `ALLOW_INSECURE_HTTP=yes`), the unit tests' in-process verifiers, and `lab/suite/physical.py`, whose verifier runs as
  the user who called sudo on a random port.
- **Decision:** over plain `http://` the agent sends nothing until it knows who owns the other end of the connection.
  After the TCP handshake and before the first byte, it reads `/proc/net/tcp` and `tcp6` and finds the one live entry
  (`ESTABLISHED` or `SYN_RECV`) whose local address is its peer and whose remote address is its own. The connection is
  used only if that socket belongs to root or to the agent's own user. Every request is a new connection and is checked
  again. `--allow-insecure-http` and `ALLOW_INSECURE_HTTP=yes` turn the check off, as they already allowed plain `http://`
  where anyone could answer. Plain `http://localhost` is refused: the address must be written out (`127.0.0.1`,
  `[::1]`).
- **Rejected alternatives and why:** (1) plain-http loopback only below `ip_unprivileged_port_start`: the development
  verifier's default 8080 and the random port of `lab/suite/physical.py` are above it, and root can lower the value
  (to 0, as some container runtimes do inside their containers), so the rule would both break the documented flow and
  depend on a setting. (2) The verifier proves its pinned key before anything is sent: it needs a key pinned (the
  service runs without one), a new step in the protocol, and a listener that relays to the real verifier passes the
  proof and still reads the plain-text evidence; only encryption to the verifier would stop that, which is `https://`. (3) Checking who owns the listening
  port, by port: raced by a listener that binds between the check and the connection, and blind to `SO_REUSEPORT` groups
  and to `[::1]` against `127.0.0.1`. The chosen check reads the socket of this very connection. (4) Plain http only
  with the allowance, also to loopback: breaks the lab's and the tests' root-run verifiers for no gain. (5) `SO_PEERCRED`:
  only for Unix sockets.
- **Consequences:** a verifier started as an ordinary user on the same PC, as on the real PC on 2026-12-10 (E-064), needs
  `--allow-insecure-http`, and then any local user who takes the port first gets the data for that run;
  `lab/suite/physical.py` passes the flag. A socket that root created and handed to another process (socket activation
  with `User=`, a root proxy in front of a user's service) is trusted. A verifier in another network namespace is not
  listed and is refused. A checked request is refused when the agent's environment sends it through a proxy (`http_proxy`; the review's RL-1 found that the check would otherwise judge the proxy's socket, and a root-run proxy passes it on to whoever listens on the verifier's port): the message names `no_proxy`, `https://` and the allowance. Connecting directly instead was rejected: it would ignore a proxy the administrator set, without a word. `https://` keeps its proxy.
- **Evidence:** E-151; [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md);
  `tests/test_audit2_local.py` (`test_l1_*`); [INV-10](security-invariants.md#inv-10), [INV-19](security-invariants.md#inv-19).

### D-075

**Keyboards and mice lose the tag `uaccess` before systemd gives it; a hidraw node by its report descriptor**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-15 (E-154, KI-83).
- **Context:** `openrgb-udev-rules` tags every node below about 120 keyboards and many mice with `uaccess` (`SUBSYSTEMS=="usb|hidraw"` matches the USB
  device as a parent), and Solaar's rule every hidraw node of a Logitech device. systemd's `73-seat-late.rules` then gives the person at the screen
  read and write access to the event, mouse, hidraw, hiddev and USB nodes. Each of these carries keystrokes (the USB node after taking the interface
  from usbhid, which needs no capability), and an event node also lets a program grab the keyboard and type into it ([KI-83](known-issues.md)).
  OpenRGB needs the hidraw node of the interface it drives, a few of its detectors the USB node; Steam needs its controllers' hidraw and USB nodes;
  games read controllers through event nodes. The desktop opens keyboards and mice through logind, not through these ACLs.
- **Decision:** `72-tgos-input-access.rules`, read after every rule that tags and before 73-seat-late, takes the tag from nodes that have it: event and
  mouse nodes with `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD`, `ID_INPUT_MOUSE`, `ID_INPUT_POINTINGSTICK`, `ID_INPUT_TOUCHPAD`, `ID_INPUT_TOUCHSCREEN`,
  `ID_INPUT_TABLET` or `ID_INPUT_TABLET_PAD` unless `ID_INPUT_JOYSTICK=1` (the four pointer kinds after the independent review, RI-5); USB nodes of
  devices with a boot keyboard or boot mouse interface, except Valve's; hidraw and hiddev nodes whose HID device declares keyboard input, as
  `/usr/libexec/tgos/tgos-hid-keyboard` reads the report descriptor (a Keyboard or Keypad collection, or a main item with a usage on the Keyboard/Keypad
  page; when it cannot tell, the tag goes), with one exception for Valve's controllers ([D-077](#d-077)). With `uaccess` it takes systemd's own
  `xaccess-debug-appliance` (70-uaccess.rules gives both to what its hardware database calls a debug appliance, and either starts the helper), and it
  also looks at a node that has only that tag. The build refuses a udev older than 261, and `udev-check.py` stops a rule that gives the tag back
  before systemd's step (to a USB node too, since the review's RI-3), an `xaccess-*` tag on such a node that the rule does not take away (or one given
  after it), another start of the uaccess helper for it, and (since RI-4) a rule or hardware database entry read before the rule that changes a
  property it reads (`ID_INPUT_JOYSTICK`, `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD`, `ID_INPUT_MOUSE`, `ID_USB_INTERFACES`). The 14 such entries of systemd
  v262.2's own `60-input-id.hwdb` were read and are named in its list; they call pedals, rudders and an RC adapter game controllers, and take keys
  or the mouse from LED controllers and from Logitech keyboards and mice where input_id guessed wrong.
- **Rejected alternatives and why:** (1) Event nodes only: hidraw, hiddev and USB nodes still carry every keystroke. (2) Every node below a tagged
  device: RGB control of every keyboard and Steam's controllers would stop. (3) hidraw nodes by the interface's boot protocol only, without
  reading the descriptor: keyboards that send keys on a second, non-boot interface (n-key rollover) would keep it. (4) Replacing or rewriting
  `60-openrgb.rules`: over a thousand generated lines that change with every OpenRGB update, and it would not cover Solaar's file or the next package that does the
  same. (5) A rule right after 60-openrgb that only undoes OpenRGB: the same problem with every other file. (6) Taking the hidraw nodes of every mouse
  too: OpenRGB drives many mice through the mouse interface (147 of its detectors ask for the mouse collection), whose reports carry no keys. That
  argument holds only for mice whose lighting interface declares no keyboard. As first written this entry said that mice keep their lighting; the
  independent review (RI-2) showed that Logitech's G mice do not: they take HID++ (lighting, DPI) on an interface that also declares a keyboard
  (a wired G502 X: interface 1; behind a Lightspeed receiver: the HID device that hid-logitech-dj makes for the mouse, which begins with a keyboard
  descriptor), so this decision takes them (read in the sources and a published descriptor, not run). (7) Removing the package: the same loss of RGB,
  and the next base brings it back. (8) Keeping the hidraw nodes of a USB device that has no boot keyboard interface (the review's suggestion for
  RI-2): the boot protocol is a promise to the BIOS, not a list of what carries keys. Keyboards that send keys on a `03/00/00` interface (n-key
  rollover; the G502 X's interface 1 is one) would keep them as long as the device has no boot keyboard interface, and a Bluetooth device has no USB
  interfaces at all. No test can show that no real keyboard is built so. It would not even bring back Lightspeed mice: their receiver (`046d:c539`)
  has a boot keyboard interface. (9) Leaving touchpads, touchscreens, tablets and pointing sticks out, as the first version did (RI-5): such a node
  reads where the person touches or draws, and written to, it moves and clicks the desktop's pointer; the DualSense's touchpad is a node below a
  device that OpenRGB names. Nothing of the desktop needs the ACL: KWin and gamescope open these devices through logind (gamescope's `wlserver.cpp`
  creates a wlroots session and its libinput backend; wlroots' side was not read), and Steam reads the DualSense's touchpad through the controller's
  hidraw node, which declares no keys and stays (read in SDL, not run). A program that reads a tablet or touchpad node itself loses it where a base rule
  gave it; which ones the base has (OpenTabletDriver is not in it) was not checked.
- **Consequences:** a program of the person at the screen can no longer read, grab or type into a keyboard's, mouse's or other pointer's event node,
  or read keys from its hidraw, hiddev or USB node where the descriptor or the boot interface shows keys. Lighting and settings that a device takes on
  an interface that also declares keys stop working in OpenRGB and Solaar: Logitech's G mice, wired and through a Lightspeed receiver, and a Logitech
  keyboard's own HID device behind a receiver or over Bluetooth. The way back is a local rule for that one device, read after 72 and before 73, that names the device's own HID device; for a device
  behind a receiver the receiver's USB numbers would also give back every keyboard paired with it (docs/linux-annoyances.md) [UNTESTED]. Left open:
  a Logitech receiver's vendor interface (DJ reports carry the paired keyboards' keys), writable vendor interfaces, the USB node of a keyboard without
  a boot interface, the keys of a Valve controller's lizard mode ([D-077](#d-077), KI-109), input-remapper's root reader-service while its GUI
  is in use (KI-110), `/dev/uinput`, Xwayland and the group `input`.
  `udev-check.py` does not follow a rule or hardware database entry that clears the touch and tablet properties: libwacom's database sets
  `ID_INPUT_TABLET=0` on the keyboard and mouse nodes of the tablets it knows, which keep their key or mouse property. It relies on systemd 261's tag
  semantics: on 255.4 and 259.5 the real udevadm still queued the uaccess helper (E-154).
- **Evidence:** E-154; [record](../evidence/input-devices-2026-12-15/README.md); `tests/test_input_access.py`.

### D-076

**input-remapper's service: only root owns its bus name, only root and `wheel` call it**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-15 (E-154, KI-84).
- **Context:** input-remapper's bus policy file lets more accounts call its service than need to; the service runs as root (enabled by
  Bazzite) and relies on that file ([KI-84](known-issues.md)). Its users: the GUI and the autoload at login, which run as the person at the screen and call over the system bus; the
  udev rule and the service, which run as root. TGOS's installer puts the person into `wheel`. dbus-broker reads `at_console` only for users compiled
  into it.
- **Decision:** TGOS replaces `/usr/share/dbus-1/system.d/inputremapper.Control.conf`: default `deny own` and `deny send_destination`; root
  `allow own` and `allow send_destination`; group `wheel` `allow send_destination`. `image/build/dbus-check.py` reads the whole bus configuration as
  the bus does and stops the build unless root may own and call, `wheel` may call, and nobody else may do either.
- **Rejected alternatives and why:** (1) Root only: the GUI and the autoload at login stop working for the person at the screen. (2) `at_console`:
  dbus-broker does not apply it to the person at the screen. (3) Disabling or masking the service: input-remapper stops loading key maps at boot,
  the GUI starts it again with `pkexec` after a password, and while it runs the name is still open to everyone. (4) Removing input-remapper: a
  feature of the base goes for a fault that a policy file narrows. (5) A caller check or polkit in the service, `set_config_dir` limited to the
  caller's folder: the right fix, but it means changing input-remapper's Python code in the image, which every update of the package would undo
  silently; it is left to upstream (draft in the record).
- **Consequences:** other users and service accounts get `AccessDenied` and cannot own the name. A member of `wheel`, and so every program of the
  person at the screen, can still call every method; the session is not protected from its own programs (as with `/dev/uinput`). A second account
  that should use input-remapper must be in `wheel`. `rpm -V input-remapper` reports the file as changed. The bus is not the only way to
  a program of input-remapper that runs as root: see [KI-110](known-issues.md) (medium; the independent review's RI-6). This decision does not change that.
- **Evidence:** E-154; [record](../evidence/input-devices-2026-12-15/README.md); `tests/test_input_access.py`;
  [dbus runs](../evidence/input-devices-2026-12-15/dbus/summary.txt).

### D-077

**A Valve controller keeps a hidraw node that also declares lizard mode's keyboard; no other exception by maker**

- **Status:** accepted. UNIT; the devices' side read in the sources, not run.
- **Decided:** 2026-12-15 (E-154, the independent review's RI-1; [KI-109](known-issues.md)).
- **Context:** [D-075](#d-075) takes every hidraw node whose report descriptor declares keys. Valve's controllers in "lizard mode" (without Steam)
  make keys and a pointer from their buttons and pads, and their descriptors declare a keyboard for that. By cable, the 2015 Steam Controller, its
  wireless dongle and the Steam Deck carry the keyboard and the mouse on USB interfaces of their own, and SDL reads the vendor interface, which
  declares no keys (`HIDAPI_DriverSteam_IsSupportedDevice`: interface 2 by cable, 1 to 4 on the dongle; for the Deck SDL accepts every interface).
  The Steam client's own code is closed and was not read; what it opens is inferred from SDL. Over Bluetooth the 2015 controller (`28DE:1106`, not
  in hid-steam's table, so hid-generic) is one HID device for everything, and SDL takes any interface there. The 2026 controller
  (`28DE:1302` by cable, `1303` over Bluetooth) has one interface for everything by cable too; hid-steam (Linux master) starts the
  real device without a hidraw node and puts the node on a client HID device with the same descriptor and the same numbers. So D-075 as first written
  would take these nodes from Steam Input. Valve's rule (steam-devices) gives them with `KERNELS=="000[356]:28DE:*"` and, in older versions,
  `KERNELS=="*28DE:*"`. No real Valve controller's descriptor was read.
- **Decision:** `tgos-hid-keyboard` answers `valve-controller` in place of `keyboard` for a hidraw node whose own HID device (the node's parent in
  `/sys`, `BUS:28DE:PRODUCT.N`) carries Valve's vendor number and whose descriptor declares, besides the keyboard, a collection on a vendor-defined
  page (0xFF00 to 0xFFFF; read strictly: every page that may count at the collection must be such a page). The rule keeps the tag on a hidraw node for
  `none` or `valve-controller`; a hiddev node keeps it only for `none`. Event, mouse and USB nodes are not changed by this.
- **Rejected alternatives and why:** (1) Valve's vendor number alone, as the review proposed (`KERNELS=="*:28DE:*"`): `KERNELS` matches any parent, so
  a keyboard of another maker below a hub or a HID device with Valve's number would keep its node, and so would the Steam Deck's and the 2015
  controller's keyboard interfaces, which Steam does not read. (2) Bluetooth only (bus `0005`): misses the 2026 controller by cable. (3) A list of
  Valve's product numbers: it changes with every controller, and it does not tell a keyboard interface from the controller's own. (4) No exception:
  Steam Input loses the 2015 controller over Bluetooth and the 2026 controller. (5) A vendor collection beside the keyboard for every maker: it gives
  back every keyboard whose lighting collection is in the same HID device as its keys.
- **Consequences:** Steam keeps these nodes; the tests show it in four cases, with Valve's older and current rules. A program of the person at the screen can
  read the keys and pointer reports that such a controller makes in lizard mode, and write to it, as Steam does (KI-109). A device that claims Valve's
  number and declares a keyboard and a vendor collection in one HID device keeps its hidraw node: the number is what the device says of itself. A
  program cannot make up such a device (`/dev/uhid` is root's in TGOS); a keyboard built or reprogrammed to look like one can. The keyboard and mouse
  interfaces of Valve's wired controllers, and every Valve HID device without a vendor collection, are taken as before. Not checked: the receivers
  of the 2026 controller (`28DE:1304`, `1305`; SDL reads their interfaces 2 to 5), whose descriptors were not read; such an interface keeps its node
  if it declares no keys or declares Valve's collection with them.
- **Evidence:** E-154; [record](../evidence/input-devices-2026-12-15/README.md) section 9; `tests/test_input_access.py` (the `test_ri1_` tests).

### D-051

**The check of the game drives is read-only and does not set up mounts**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the work on everyday annoyances; [E-111](../DEVELOPMENT.md)).
- **Context:** Games on a second drive fail in several ways: the drive is not mounted at login, it is NTFS, it is read-only, it belongs to root, or it was mounted with `noexec`. A cure would mean writing `/etc/fstab` or a mount unit, or changing
  an owner, for a drive that a program cannot identify in a cloud container and that may hold Windows' data.
- **Decision:** `ujust check-game-drives` only reads Steam's list of libraries and the table of mounts, and prints what is wrong and the command to run (`chown`, an `/etc/fstab` entry with `nofail`). It changes nothing, starts nothing and asks
  for no password; a test runs it, over runs that reach every branch, under an audit hook that fails on any write, rename, removal or started program.
- **Rejected alternatives and why:** (1) A recipe that mounts the drive at every start (an `/etc/fstab` line or a unit): a wrong line can stop a start, the drive may be a Windows drive that must not be touched (CONTRIBUTING.md rule 5), and nobody
  has tried it on a TGOS PC. (2) A recipe that changes the owner of the library: on a drive that holds other things it changes more than the games. (3) No check, only a paragraph: the causes look alike to the person (Steam shows "not installed" for most of them).
- **Consequences:** The person runs the printed command. The recipe is useful only where Steam's list exists. Whether the messages are right on a PC is [UNTESTED] (KI-76).
- **Evidence:** [docs/linux-annoyances.md](linux-annoyances.md), `tests/test_game_drives.py`, [record](../evidence/fixes/everyday-tweaks/README.md).

### D-071

**rpm-ostree asks for an administrator's password before it changes what the next start runs, or keeps root's update from it**

- **Status:** accepted; widened by the review of E-152 (RU-1), which added `upgrade` and `repo-refresh`. UNIT: node stood
  in for polkitd's duktape; no running polkitd has shown it.
- **Decided:** 2026-12-15 (E-152).
- **Context:** Bazzite's polkit rule `org.projectatomic.rpmostree1.rules` answers yes, without a password, for
  rpm-ostree's `rollback`, `cleanup`, `cancel`, `install-uninstall-packages`, `upgrade`, `repo-refresh`, `reload-daemon`
  and `client-management` (recorded in the lab images of 2026-12-03). rpm-ostree's own `.policy` file asks for an
  administrator's password for all of them except `client-management`. So any program of the logged-in administrator could
  make the previous, older version the next start (it still gets `met`, KI-29), drop the update that the daily updater
  loaded, stop root's update, or layer packages ([KI-96](known-issues.md), second audit U-1). TGOS closed Bazzite's own
  rollback tools for a different reason ([D-029](#d-029)), but not rpm-ostree's D-Bus interface. The review of the first
  version (RU-1) found two more ways through the actions it had left to the base, read in the sources of rpm-ostree 2026.3,
  ostree 2026.4, bootc 1.17.1 and uupd 1.5.10, not run
  ([28 facts](../evidence/audit-2026-12-15/second-audit/fixes/update-path-source.txt)):
  - `rpm-ostree upgrade --lock-finalization` stages the newest version locked, and ostree does not apply a locked
    version at shutdown. rpm-ostree upgrades from the first deployment, so from that staged one; root's daily
    `rpm-ostree upgrade` (uupd on a PC with local rpm-ostree changes) then finds "No upgrade available" and the lock
    stays. On a PC without local changes, uupd's `bootc upgrade` undoes the lock.
  - rpm-ostree's daemon refuses a new transaction while one runs, for every caller. A download through `repo-refresh`
    (`refresh-md`, `DownloadUpdateRpmDiff`) is such a transaction, so a program that starts one again and again keeps
    root's update from running.
- **Decision:** `image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules`, which polkitd reads before the base's
  file (the files of all folders sorted by name, the first rule that answers decides), answers for 13 actions as rpm-ostree's
  `.policy` does: `AUTH_ADMIN_KEEP` in an active local session, `AUTH_ADMIN` otherwise. The actions are `rollback`,
  `cleanup`, `cancel`, `upgrade`, `repo-refresh`, `install-uninstall-packages`, `install-local-packages`, `override`,
  `deploy`, `rebase`, `bootconfig`, `finalize-deployment` and `repo-modify`: every action that changes what the next start
  runs or where packages come from, or that starts a transaction which can keep root's update from the next start.
  `reload-daemon` and `client-management` are left to the base: every rpm-ostree command needs `client-management`, and
  rpm-ostree never asks for it interactively. `image/build/polkit-check.py` stops the build if a rules file that polkitd
  reads earlier names rpm-ostree's actions. Step 3 of `build.sh` no longer changes the mode of a folder that the base has.
- **Rejected alternatives and why:**
  - Leaving the base's rule and documenting it: a silent rollback to an older version that still gets `met`, or a daily
    `cleanup -p`, needs no privilege at all. A password for commands that an owner rarely types costs little.
  - `polkit.Result.NO` for these actions: going back must stay possible from the desktop ([D-028](#d-028); a
    constraint of this work). With `NO`, a desktop user would need a terminal and `sudo`.
  - Replacing or editing the base's file (the same name in `/usr` or `/etc`): a file in `/usr` would hide every later
    change of the base's rule, and a file in `/etc` survives updates, so a change of TGOS's would never arrive (the
    problem of KI-101). A separate file read first changes only the 13 actions.
  - `AUTH_SELF` (the user's own password): an account outside `wheel` could then roll back with its own password, which is
    more than rpm-ostree's own default allows. For the installer's first account, which is in `wheel`, the window is
    the same.
  - `AUTH_ADMIN` without keep: rpm-ostree's own default keeps the authorization for a few minutes in an active
    session. Matching it is the least surprise; the harm is the same whether one or two commands follow.
  - Leaving `upgrade` to the base (the first version): it lets a program lock the next update (above). A narrower rule is
    not possible: polkit sees the action, not the method's options (`lock-finalization`), and `rpm-ostree upgrade --check`
    and `--preview` use the same action. Its cost is a password for `rpm-ostree upgrade` typed without `sudo`. No program
    of the desktop user was found that calls it in the background: the daily `uupd`, the updater app's "Start update"
    (`uupd-manual.service`) and `rpm-ostreed-automatic` run as root, and the base has no Discover, GNOME Software or
    PackageKit daemon. rpm-ostree asks polkit with interaction allowed, so such a program would open the password window
    instead of failing silently. That nothing of the desktop does is not shown (lab check 10 of the record).
  - Leaving `repo-refresh` to the base: the reviewer's reason, that a download makes uupd skip the update on the bootc
    path, does not hold (uupd 1.5.10 runs the update after a check that found nothing, and uupd 1.5.9 did so in 0.1.7's
    runs), but the busy daemon does. Its cost is a password for `rpm-ostree refresh-md` typed without `sudo`.
  - An unlock step of TGOS's own after uupd (for example `rpm-ostree finalize-deployment` or a check of the staged
    deployment's lock): it would act on a lock that root set on purpose, too, and adds a program on the update path. The
    password closes the way for the desktop and leaves root's choices alone.
- **Consequences:** `rpm-ostree rollback`, `cleanup`, `cancel`, `install`, `uninstall`, `override`, `upgrade` (also
  `--check` and `--preview`) and `refresh-md` typed without `sudo` now ask for the password in the desktop's window. A text
  console needs `sudo`. Root is never asked: the daily update, the updater app's "Start update", TGOS's services and
  `ujust` recipes (`pkexec`) are unchanged. Bazzite's own `ujust` recipes were not read; one that runs these commands as
  the user now asks. A program of the desktop that asks rpm-ostree for these actions in the background would now open the
  password window; none was found. Not closed by any polkit rule: uupd skips the daily update when the 5-minute load,
  the memory use or the network is above its limits, or the network is metered (a user can mark a connection so without a
  password), so a program of the desktop that keeps one of them high at the update's time still keeps the update away
  (a residual, [KI-96](known-issues.md)). One more way was closed by a file instead of a rule (the second review, RU2-2):
  uupd's lock `/run/uupd.lock` is created 0644 and never removed, and `flock` needs only read access, so a program could hold
  it and end every later run at once with exit 0. `image/files/usr/lib/tmpfiles.d/tgos-uupd-lock.conf` (`f /run/uupd.lock 0600 root root -`)
  makes it root's alone before uupd runs; uupd opens an existing file without changing its mode (uupd 1.5.10, `pkg/filelock`). On a running system
  that is **[UNTESTED]**. A later base whose rule is named
  before `49-tgos-rpm-ostree.rules` and names rpm-ostree stops the build, and a person decides. A rule that answers for
  every action without naming rpm-ostree is not seen by the check.
- **Evidence:** E-152; [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md);
  [audit](../evidence/audit-2026-12-15/second-audit/updates-audit.md);
  [review](../evidence/audit-2026-12-15/second-audit/review/updates/README.md); `tests/test_audit2_updates.py`
  (`test_u1_*`); `tests/test_audit2_updates_review.py` (`test_rr1_*`); [INV-16](security-invariants.md#inv-16);
  [KI-96](known-issues.md).

### D-072

**The update keys stay in `/etc` and are put back from the image's copy at every start**

- **Status:** accepted. UNIT. That `/usr/etc` holds the keys on a running TGOS, and that SELinux lets the unit write
  `/etc/pki/containers`, are not shown.
- **Decided:** 2026-12-15 (E-152).
- **Context:** TGOS's rule for updates names two key files, `/etc/pki/containers/tgos-updates.pub` and
  `tgos-updates-backup.pub`. An update keeps a changed `/etc` file (ostree's 3-way merge), and `tgos-update-rule`
  compared only the rule, so a PC whose key file was changed once kept that key across every update. A new key after a
  theft (threat model R8) would never reach it, and the journal said "signed" ([KI-101](known-issues.md), second audit
  U-3).
- **Decision:** the key paths stay in `/etc`. At every start `tgos-update-rule` compares each key file that the running
  version's rule names under `/etc` with the image's copy in `/usr/etc` (ostree keeps the image's own `/etc` there), and
  writes the image's bytes if the file differs, is missing or is a link. It logs each one, says "signed" only if nothing
  was put back, and fails the unit if a copy cannot be read or written. The unit may write `/etc/pki/containers`.
- **Rejected alternatives and why:**
  - Option A, key paths in `/usr` (`/usr/etc/pki/containers/...` or `/usr/share/tgos/keys/...`), as the audit
    suggested. It is the cleaner end state, but not now:
    - the `/etc` path is the one shown PHYSICAL to accept updates (E-064, E-069); a `/usr` path is shown with no real
      bootc, rpm-ostree and SELinux;
    - a mistake there fails closed on every PC at once, and the fix for it would have to be accepted under the broken
      rule;
    - the switch tool from stock Bazzite ([D-063](#d-063)) writes the rule into a running Bazzite, whose `/usr` it cannot
      write;
    - `lab/github-update-test.sh` swaps the `/etc` keys to show a refusal;
    - every PC's `policy.json` would be rewritten once, with a journal line that reads like a repair.

    It can follow once a lab run has shown a `/usr` path with the real tools.
  - Logging a different key without putting it back: the stolen key would stay trusted, and the journal is not read on
    a game PC.
  - Doing nothing: the finding stays.
- **Consequences:** on a PC whose keys are the image's, nothing is written and the journal is unchanged. A key that root
  put at TGOS's path is replaced at the next start; images of one's own need another key file and another address. Root
  can still change the key between two starts, as with the rule itself (outside the threat model). When the image's keys
  change, every PC gets them at the first start of the new version. Since the review of E-152 (RU-2) the program reads a
  key file only if it is a regular file no larger than the image's copy, without following a link and without blocking;
  a FIFO, a device or a larger file is put back like a changed one. Since the second review (RU2-1) a key that has a second name, is not root's or is writable by group or others is put back too (checked on the opened file), and a `policy.json` with one of these marks, or that is a link, is written again as a root-owned 0644 file, with its content read through the link so that the administrator's other rules stay: a program that can still write the file after the repair could open the rule again, and root's daily update reads it. It repairs `policy.json` before it looks at the keys,
  and an error in the key check fails the unit after the rule is back. The unit has a start timeout of 60 s, so a hang
  cannot hold `uupd`, which waits for it, for ever.
- **Evidence:** E-152; [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md);
  [review](../evidence/audit-2026-12-15/second-audit/review/updates/README.md); `tests/test_audit2_updates.py`
  (`test_u3_*`); `tests/test_audit2_updates_review.py` (`test_rr2_*`, `test_ru2_*`), `tests/test_audit2_updates_review2.py` (`test_rr2x_*`, `test_gap2_*`); [INV-16](security-invariants.md#inv-16);
  [KI-101](known-issues.md); `/usr/etc` seen on installed systems:
  [VIRTUAL](../evidence/fixes/real-pc/menu/update-and-key-file.txt),
  [PHYSICAL](../evidence/physical/settings-2026-12-15.txt).

### D-073

**The dashboard starts its units through a pkexec trigger with one word, not through a polkit rule for `manage-units`**

- **Status:** accepted. Since E-727 seen with a real polkitd (124) and systemd (255), UNIT; with the base's own pkexec and polkit 127 in a VM: VIRTUAL, E-736.
- **Decided:** 2026-12-15 (E-153), after the second audit's H-1 (KI-95).
- **Context:** the dashboard's Refresh and Run attestation start `tgos-status.service` and `tgos-attest.service`, and the
  user of the active local session must be able to do that without a password (INV-18). Until now a polkit rule said yes to
  systemd's `org.freedesktop.systemd1.manage-units` for `start` and `restart` of the two units. systemd gives polkit only the
  unit and the verb for that action (seen in systemd 255; 262 not read), so the yes also covered the job mode the caller
  chose: `--job-mode=flush` cancels every queued job of the system, a reboot included (after `tgos-mode general --reboot`
  that leaves General selected with no undo, the case INV-14 needs), `replace-irreversibly` makes a reboot fail while the
  job runs, and `ignore-dependencies` drops the unit's ordering.
- **Decision:** no polkit rule for `manage-units`. A pkexec helper, `/usr/libexec/tgos/tgos-dashboard-trigger`
  (`packaging/dashboard/tgos-dashboard-trigger`, `python3 -I`, imports nothing of TGOS), accepts exactly one argument,
  `status` or `attest`, and runs `/usr/bin/systemctl start --job-mode=fail` for the unit itself, waiting for the job as
  before. Its polkit action `org.tgos.dashboard.trigger` is `yes` for the active local session and `no` for inactive and
  remote sessions (so no dialog appears there either), with `exec.path` pinned to the helper. The dashboard runs it as
  `/usr/bin/pkexec /usr/libexec/tgos/tgos-dashboard-trigger status|attest`. The `restart` verb, which the dashboard never
  used, is gone. The trigger runs `systemctl --no-ask-password start --job-mode=fail UNIT` (RD-3, review of the first fix):
  without the option, systemctl run as root with a terminal as stdin forks `systemd-tty-ask-password-agent --watch`, and
  a user who ran `pkexec .../tgos-dashboard-trigger attest` in a terminal would see, and could answer, every system
  password query (a disk passphrase, say) for as long as the job runs, up to 180 s. The first version of this record said
  that `--no-ask-password` was no longer needed because polkit never asks for the trigger; that is about polkit's dialog,
  not about systemd's own queries, and was wrong. The image build stops when the installed trigger does not refuse a job mode.
- **Rejected alternatives and why:**
  1. Keep the rule and narrow it by a detail: systemd passes no detail for the job mode, so a rule cannot tell `flush` from
     `replace`.
  2. A polkit rule that checks the caller's program (`subject` or a spawned check): polkit's rules see the subject's user,
     session and groups, not the command line of `systemctl`; a program of the user can call systemd's D-Bus interface
     directly.
  3. A D-Bus or socket-activated service of TGOS's own that starts the units: more code running as root and a new interface
     to secure, for two words.
  4. Let the dashboard ask for an administrator's password for Refresh: the aim was that these
     two stay without a password, and the boot snapshot is often stale after a login (KI-01).
  5. `--job-mode=replace` in the trigger (systemctl's default, what the dashboard's `systemctl start` used before, and the
     audit's suggestion): it reverses jobs that are already queued and not irreversible, for the unit and for what its
     transaction pulls in (`sysinit.target`, for `tgos-attest.service` until [D-375](#d-375) also `network-online.target` and what that wants, and a
     stop of `shutdown.target` by the default `Conflicts=`), for example while root isolates to `rescue.target`. `fail`
     refuses such a start instead, and still joins a start job of the unit that is already queued (the boot snapshot), so
     the dashboard loses nothing it needs. This is systemd's documented meaning of the modes; neither was tried here.
- **Consequences:** an ordinary user can still start the two units as often as the units' start limits allow
  (`StartLimitBurst`), as before, and the attestation unit still runs for minutes. `systemctl start tgos-status.service` as
  that user now asks for an administrator's password (systemd's default). The trigger is found by the window only at
  `/usr/libexec/tgos`; an installation with another `LIBEXECDIR` falls back to `pkexec` of the `tgos` CLI, which asks for an
  administrator's password. What a lab run must show is listed in the record.
  **A process outside any session is mapped to the user's display session** (RD review, N-1): polkit's `sd_uid_get_display` gives
  the session the user has at the seat. A login over SSH is a session of its own and gets `no`, but what it starts through
  `systemd-run --user` gets `yes` while the same user is active at the seat. The rule it replaces behaved the same (it tested
  `subject.local && subject.active` on the same mapping). A locked session is still the active one for polkit, so its programs get
  `yes` too, until another session comes to the front. The trigger starts only the two units, so nobody gains anything the active
  session did not have; a different user, or no active session, gets `no`. Seen with polkit 124 (E-727).
- **Evidence:** E-153, [record](../evidence/audit-2026-12-15/second-audit/fixes/dashboard.md),
  [audit](../evidence/audit-2026-12-15/second-audit/helper-audit.md); `tests/test_audit2_dashboard.py`;
  [INV-18](security-invariants.md#inv-18).

### D-074

**Attestation files named on the command line are untrusted; the pkexec dialog for `tgos` shows the command line; programs by absolute path**

- **Status:** accepted. **[UNTESTED]** with a real polkitd and pkexec.
- **Decided:** 2026-12-15 (E-153), after the second audit's H-2 and H-3 (KI-98, KI-99).
- **Context:** a program that runs as the desktop user can change how the user starts the dashboard (a desktop entry in
  `~/.local/share/applications`, an alias, an autostart entry) and can put programs first in `PATH` (`~/.local/bin`). With
  `--attestation-file` and `--attestation-conf` it made the window show its own signed result as "MET - physical TPM",
  valid and current, next to the root helper's status, with the actions on. The polkit action for `pkexec /usr/bin/tgos`
  had one fixed message for any arguments, so `tgos attest --verifier http://ATTACKER` looked like the dashboard's own
  request. The window ran `pkexec` and `systemctl` by name and found `tgos` through `PATH`.
- **Decision:**
  1. A result or verifier key named with `--attestation-file` or `--attestation-conf` is shown as UNTRUSTED TEST DATA, with
     an error notice, and is never checked or used (never usable or current, so the Games page does not use it either). Run
     attestation and both mode switches are off; Refresh stays, because it only has root measure this machine again. The
     status source stays what it is. The review of the first fix (RD-1) found that `--status-file` and
     `--testing-env-run-dir` did **not** get this treatment for the result: a result embedded in a status file the user chose
     was checked against root's pinned key, and its reset counter and mode came from the same file, so a genuine result of
     another PC of the same verifier, or of an earlier boot, was shown as valid and current. The two options now mark the
     attestation as untrusted too (the notice names them); `tests/test_audit2_dashboard.py` `test_rd1_*`.
  2. The message of `org.tgos.dashboard.run-tgos` ends with `$(command_line)`, as polkit's default for pkexec does; the
     requirement stays `auth_admin`, not kept. `$(command_line)` joins the arguments with single spaces (N-2), so arguments
     that contain spaces cannot be told from several arguments in the dialog (`tgos mode 'a b'` and `tgos mode a b` look
     the same). Accepted: a user who reads the dialog sees every word that root would read, and `tgos` refuses unknown ones.
  3. The window runs `/usr/bin/pkexec`, `/usr/libexec/tgos/tgos-dashboard-trigger`, `/usr/libexec/tgos/tgos-mode`, and
     `tgos` as `/usr/bin/tgos` or `/usr/local/bin/tgos` (the first that is an executable file), never through `PATH`.
  4. The hidden option `--now` (a fixed clock for tests) is accepted only with `--status-file` or `--testing-env-run-dir`
     (RD-2). With root's own files it would make an expired result "current" and a three-day-old snapshot "fresh",
     labelled "Root status helper", with no notice, and it also stopped the window's reload when it was used again.
     Chosen over marking it as untrusted: the two options already show the data as untrusted test data and switch the actions
     off, so a clock that is fixed there changes nothing that is trusted. `--screenshot` is not enough (it renders root's
     own files); a refused `--now` ends with exit 2 and a message.
  5. A game list named with `--games` or `$TGOS_GAMES_FILE` (which `~/.config/environment.d` can set for every program)
     is shown with an error notice "UNTRUSTED TEST DATA" and the Games page's heading says so (RD-4, KI-106). The list says
     which checks each game needs, so a profile with `checks: []` made every game "Platform requirements satisfied" on a
     `not_met` machine. The page is still shown (the list is how a developer tries the page); the image's own list, found in
     the packaged places, is not marked.
- **Rejected alternatives and why:**
  1. For the options, read both files only when root owns them and nobody else can write them (as `read_root_json` does):
     the tests run as root, where every temporary file is root's, so they could not show the fault; and a root-owned old
     result (in `evidence/` or an old deployment) would still be shown as this machine's.
  2. Bind a result to this PC's AK (`subject.ak_name` against `/var/lib/tgos/ak.pub`): once the options are untrusted, only
     root's agent and helper write the files the dashboard uses, so the binding adds nothing against an ordinary user; and
     after the agent makes a new AK a genuine result would be shown as foreign until the next attestation. Left as a
     remaining point of KI-98.
  3. Drop the action `org.tgos.dashboard.run-tgos`, so that polkit's own message applies: the same effect, but the dialog
     loses the TGOS icon and description, and `tests/test_dashboard_packaging.py` and INV-18 name the action.
  4. A helper with a fixed grammar for each operation of `tgos` (as `tgos-mode` and the trigger): on a TGOS image the
     window already uses only those; `pkexec /usr/bin/tgos` is left for `ujust tgos-status`, `ujust tgos-mode` and
     installations without the helpers. A program of the same user can still ask pkexec for any program under polkit's
     default message, so a narrower TGOS action would not take that away; what matters is that the dialog names the
     command.
  5. Absolute paths also in the `ujust` recipes and the desktop entries: they run in the user's own shell or from the
     user's own desktop entries, which a program of the same user can change anyway; the tests of the recipes put a stand-in
     `pkexec` first in `PATH`.
- **Consequences:** `--attestation-file` and `--attestation-conf` no longer show a usable result in development or
  screenshots; a usable result needs root's `/etc/tgos/attestation.conf`. The dialog for `pkexec /usr/bin/tgos` is longer.
  An installation of the CLI outside `/usr/bin` and `/usr/local/bin` is not found by the window.
- **Evidence:** E-153, [record](../evidence/audit-2026-12-15/second-audit/fixes/dashboard.md),
  [audit](../evidence/audit-2026-12-15/second-audit/helper-audit.md); `tests/test_audit2_dashboard.py`;
  [INV-18](security-invariants.md#inv-18).

### D-078

**A PCR 2 or PCR 4 measurement on Microsoft's dbx list fails K-1, whatever the PC's own dbx holds; the optional revocations count too**

- **Status:** accepted. UNIT. No real PC and no firmware ran a revoked program for it; the logs are the test vectors and
  the lab's saved logs (E-155).
- **Decided:** 2026-12-15 (E-155).
- **Context:** K-1 judges the boot path by digest: the shim allowlist, the GRUB allowlist and the kernel's place. Neither
  allowlist was compared with the programs Microsoft revoked, and the firmware's dbx was only shown ([D-081](#d-081)). A
  PC whose dbx is stale or empty still starts a revoked, signed boot program with a known flaw (BlackLotus used one). If
  such a program is measured on a boot, the verdict should not depend on whether this PC's dbx caught it, and an
  allowlist entry that Microsoft revoked later should not keep passing. `TGOS-REV-1` in the
  [requirements matrix](requirements-matrix.md) asks for a verifier-side deny-list of PCR 4 digests; Microsoft's dbx
  list is the first part of one. Where K-1 let such a program stand before: as a PCR 2 driver, and as a shim, MokManager or
  GRUB build revoked after it was allowlisted. In the kernel's place it mostly failed already: every entry of the list
  that names a signer (416 of 445) names UEFI CA 2011 or PCA 2011, and shim logs such a `db` CA in PCR 7 after its
  SbatLevel when it verifies an image with it, which K-1 refuses (read in shim's source and `checks.py`, not seen on a
  boot; the independent review, record item 2).
- **Decision:**
  - `src/tgos/policy/measured.py` builds `DBX_REVOKED` from both tables of `src/tgos/status/dbxlist.py`: `X64` (291
    Authenticode hashes, what Microsoft's signed dbx updates carry) and `X64_OPTIONAL` (154 hashes, which they leave
    out). `interpret()` records every PCR 2 and PCR 4 extension whose SHA-256 digest is on it (`MeasuredBoot.dbx_revoked`),
    whatever its logged type: event types are not covered by the digest. `EV_NO_ACTION` records are skipped, because
    they are never extended.
  - `tgos_boot_path()` makes each distinct revoked digest a problem, listed first. So K-1 fails, and MB-2 too on a GRUB
    boot. The detail names the first event that carries the digest and how many do, the digest, the table, the date
    Microsoft added it, the list's date and its source, and says if the shim or GRUB allowlist lists it ("that allowlist
    is out of date"). K-1's evidence gets `dbx_list`: the list's date, source, number of entries and the hits. A pass
    says which list it was judged against. At most 8 digests are named, each once, and one more problem counts the
    rest; the logged device path is cut to 256 characters (independent review RX-4: one text per hit made 20,000
    appended events 33 MB of checks).
  - An empty list fails closed: no boot is accepted.
  - The same code judges `tgos status` and the verifier. The agent sends only evidence, never a list, so the
    verifier's own copy of `dbxlist.py` decides a remote verdict.
  - `tools/gen-dbx-list.py` stops, naming each digest, when Microsoft's list revokes a shim, MokManager or GRUB that
    `data/reference/shim-allowlist.json` or `grub-allowlist.json` lists. The entry must be removed on purpose first.
- **Rejected alternatives and why:**
  - A new check id (for example `SB-5` or `REV-1`) in `VERDICT_CHECKS`: it changes [D-009](#d-009)'s list, the
    dashboard and every stored result, for a rule that is part of what "the boot path is TGOS's" means.
  - Only `X64`: the optional hashes are Windows boot managers signed under PCA 2011 and three GRUB files. None is on
    TGOS's boot path, so counting them costs an honest TGOS boot nothing, and a PC that left out Microsoft's optional
    update would otherwise start them with no mark.
  - Only the PCR 4 applications that `_pcr4_applications()` classifies: it depends on the logged type, which an
    attacker can change, and leaves out PCR 2, where firmware measures the drivers it loads from option ROMs and
    `Driver####` entries. Which entries of Microsoft's list are such drivers is not known: the list names files,
    companies and CVEs, not the kind of image.
  - Judging the PC's own dbx (PCR 7) instead: a stale or empty dbx is exactly the case this decision is for. Showing
    the PC's dbx stays as D-081 decided; its alternative (4), the PC's dbx in the verdict, is still rejected.
  - Letting the agent send the list: an attester could then choose the list it is judged against.
  - A warning only: a revoked program on the boot path is not a boot path TGOS accepts.
- **Consequences:**
  - An honest TGOS boot is not affected: no allowlisted build is on either table (a test), and none of the lab's 64
    distinct saved logs has a hit ([E-155](../DEVELOPMENT.md)). On the physical PC, TGOS's PCR 4 held only shim, GRUB
    and the kernel (E-064); its PCR 2 drivers are not in the repository's evidence. A Windows boot manager that ran
    before shim already failed K-1 (FF3-6); now the detail names it as revoked too.
  - A boot on which the firmware measured a revoked program and then refused to start it fails too, although the
    program did not run: shim measures an image before it checks it (shim 16.1 `verify.c`), firmware may do the same,
    and TGOS does not tell from the log whether it ran. The person then takes the program out of the boot order and
    the ESP (K-1's remediation says so). Not seen on a real firmware.
  - The list is a snapshot (`LIST_DATE` 2026-12-01). A later revocation counts only after the list is regenerated and
    a new verifier is deployed: [KI-111](known-issues.md). When Microsoft revokes an allowlisted build, the refresh stops
    until the allowlist entry is removed, and every boot through that build then fails K-1, by design.
  - Only Authenticode SHA-256 hashes are used. Microsoft's revoked certificate (Windows Production PCA 2011), its SVNs
    and images the firmware loads without measuring them are not judged (KI-111).
- **Evidence:** E-155; [record](../evidence/dbx-verifier/README.md) with its independent review; `tests/test_dbx_verdict.py`,
  `tests/test_dbx_verdict_review.py`; [INV-11](security-invariants.md#inv-11).

### D-052

**One core dump is cut at 2 GiB; nothing is changed for memory pressure or the DualSense touchpad**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the work on everyday annoyances; [E-112](../DEVELOPMENT.md)).
- **Context:** Three complaints were looked at: a system that freezes when memory runs out, a desktop that stands still while `systemd-coredump` handles a crashed program, and a PlayStation controller's touchpad that moves the pointer.
  Bazzite ships `systemd-oomd` with Fedora's configuration, swap on zram, and `ds-inhibit` for the DualSense (E-112). systemd copies up to 32 GiB of a crashed program's memory to disk, compresses it and reads it for a stack trace, when the program's core size limit allows it (not checked for Steam games), and a game under Proton may hold far more than 2 GiB (an estimate, not measured).
  No source gives a confirmed cure for the freeze at full memory; the thread about the core dump freeze did not find its cause.
- **Decision:** `/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf` sets `ProcessSizeMax=` and `ExternalSizeMax=` to 2 GiB (both: systemd copies at most the larger one). `systemd-oomd`, zram, swap and the touchpad stay as the base has them.
- **Rejected alternatives and why:** (1) `Storage=none` or a size of 0, no core dumps at all: it takes away the cores that `coredumpctl` and a developer use, for a problem that one thread reports. (2) A lower pressure limit or duration for `systemd-oomd`, a bigger zram, a swap file or `earlyoom`: no source gives
  values that are better, a Bazzite maintainer refused a swap file as a default (issue 3409; Bazzite's guide tells a person how to make one), Fedora's bug about an oomd that kills too late was closed with its upstream issue open when the bug page was last updated, and a threshold chosen without a PC that runs out of memory could kill games sooner. (3) A udev rule that makes libinput ignore the DualSense's touchpad: `ds-inhibit` is
  installed and enabled in Bazzite's desktop build and, by one forum answer, turns the touchpad off while Steam runs; what it does outside Steam was not read (KI-77, c). A rule would make that permanent, also for people who use the touchpad as a pointer, and the gap that it would close is not shown. (4) A recipe that turns the core limit on for people who want it: it writes in `/etc`, which D-050 rejected for a trade-off of one person.
- **Consequences:** A core of a program over 2 GiB is cut and has no stacks (the kernel writes them last; seen with gdb on a small native program, [record](../evidence/fixes/memory-and-cores/cut-core-experiment.txt)): the crash is recorded, with `COREDUMP_TRUNCATED=1` in its journal entry, but gets no stack trace. It is a default although it gives something up (D-050), because what goes is the stack trace of the biggest crashes, which a player rarely needs (not measured), and the way back is one file in `/etc`. The three open points are in KI-77. The limit was not run on a PC.
- **Seen on a PC, 2026-12-16 (E-117 to E-119):** Steam games run with no core size limit, so the limit applies to them; a 3 GiB test core took about 4.3 s whole and 2.6 s cut, the cut cores had no usable stack trace, and a running Vulkan program did not stutter either way. This **weakens the reason above**: by the source of Wine and Proton, Windows games under Proton usually leave no core, so the big Proton games of the context rarely reach systemd-coredump; the one real native game core seen (1.86 GiB) was under the limit; and no stall was seen. The limit is kept on the one Fedora thread and the shorter dump; the cost (no stack for a core over 2 GiB) was seen on the PC. `systemd-oomd`'s values and `ds-inhibit`'s rule were read on the PC (KI-77).
- **Evidence:** [docs/linux-annoyances.md](linux-annoyances.md) (item 14 and the notes under "Already handled" and "Needs hardware"), `tests/test_coredump_limit.py`, [record](../evidence/fixes/memory-and-cores/README.md), [PC record](../evidence/physical/ki77-2026-12-16/README.md).


### D-053

**`game-performance`, a command from CachyOS guides, is a stand-in that starts the game and does not switch a power profile**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the work on everyday annoyances; [E-113](../DEVELOPMENT.md)).
- **Context:** CachyOS guides tell people to put `game-performance %command%` in a game's launch options. Bazzite has no such program, and a launch line with a missing command stops the game from starting (Bazzite's
  page for `gamemoderun`; one forum thread in which a mistyped copy of the line stopped a game). CachyOS's script holds the `performance` profile of power-profiles-daemon through `powerprofilesctl launch` and wraps the game in
  `systemd-inhibit`. On this base the profile daemon is tuned-ppd (E-125: the image's default is `balanced`, a profile chosen after installation stays across starts); the read of the PC lists no `powerprofilesctl`, and
  TuneD's spec file lists none in its `ppd` package. In tuned-ppd, `HoldProfile` calls `switch_profile`, which sets TuneD's own profile.
- **Decision:** `/usr/bin/game-performance` says on standard error that it is not part of TGOS and starts the program with `exec`, as `gamemoderun` does. It asks no daemon, sets nothing and writes
  nothing. The build leaves either stand-in out if the base ships a program of that name.
- **Rejected alternatives and why:** (1) CachyOS's script as it is: with no `powerprofilesctl` it ends with an error and the game does not start. (2) A stand-in that holds the profile with `powerprofilesctl launch` when it is
  there and otherwise starts the game (the first version of this change): the independent review showed that on tuned-ppd even the trial hold switches TuneD's profile, twice, for a client that is probably not installed, and that
  the held path was the part of the script that the tests could not pin (directory, umask, environment, signals). Nobody has shown that a profile speeds up a game. (3) `powerprofilesctl set performance`: the setting would stay after the game ends. (4) Nothing, with a paragraph in
  the document: the person copies the line before reading anything.
- **Consequences:** The line works and does nothing for the profile. The person who wants `performance` chooses it for the system. How many people paste this line on Bazzite is not known (one thread; KI-78 a). If a
  later base ships `game-performance` or `powerprofilesctl`, this decision should be looked at again.
- **Evidence:** [docs/linux-annoyances.md](linux-annoyances.md#15-game-performance-from-cachyos-guides), `tests/test_game_performance_shim.py`, [record](../evidence/fixes/everyday-round4/README.md).

### D-054

**No tuning change without a measurement; the measuring tool decides the level and refuses what it cannot compare**

- **Status:** accepted.
- **Decided:** 2026-12-15 (the work on everyday annoyances; [E-114](../DEVELOPMENT.md)).
- **Context:** The everyday defaults in [linux-annoyances.md](linux-annoyances.md) (shader-cache sizes, Wi-Fi power saving and the others) were chosen from guides, bug reports and kernel or driver sources. None was measured, and nobody can say whether one of them helps a game. The M7 bench ([performance.md](performance.md)) compares TGOS's two modes in lab VMs; it cannot drive a real game, read MangoHud's frame-time log or make a cold shader cache. By hand, a person compares one run with one run, with a cache, a scene or a driver state that differs each time, and MangoHud's summary file means different things in different versions (a mean of rates in 0.6.9.1, 1000 divided by a mean frame time in 0.7.2, a rank of the sorted frame times in 0.8.x).
- **Decision:** (1) A change that is made to improve how games run lands on `dev` only with a measurement record: one question and one variable; at least 5 runs of each group, alternating, in one sitting; a verdict from `gameperf.py compare` (`better` on a headline metric and `worse` on none; `no difference found` is a result and is recorded); the level as the harness prints it, PHYSICAL and not software-rendered for any claim that players benefit; and what was not shown. A change that is not meant to speed anything up needs the measurement only to show that it does not slow games down. (2) The tool is `bench/gameperf.py`. It reads MangoHud's log by column name and computes the frame metrics itself (average = frames over time, lows from percentiles of the frame times, hitch events by a written-down rule of its own). It judges a difference with an exact permutation test on the difference of the means, corrected for the number of headline metrics, and only when the change is larger than the larger run-to-run coefficient of variation and 2 %. It refuses to judge groups that differ in a fact that was not declared as the variable (setup, kernel parameters, command, driver, scene, settings), leaves out runs that are not per-frame logs or are too short, and does not call a run cold when the cache directories stayed empty. It decides the level itself (a person cannot choose it), refuses to run without an 8 GB memory cap that it has read back from the kernel (`--memory-max none` is the person's explicit choice and is written into the record), stops only the process group it started, and deletes only cache directories that it made. (3) Records go under `evidence/perf/`.
- **Rejected alternatives and why:** (1) MangoHud's own `_summary.csv` as the number: its definitions change between versions, and its average is a mean of rates in the version that was checked (3.1 % above frames over time). (2) The M7 bench's Welch t-test per metric: five runs are too few to trust an assumption about the shape of the data, hitch counts are small skewed integers, and four metrics tested at 0.05 show a false difference in about one comparison of five. (3) A fixed threshold (for example "more than 5 % is better"): it hides how noisy the machine is; here the measured noise decides, and in the evidence run two identical groups differed by 5 to 8 %. (4) Shipping the harness in the image or as a `ujust` recipe: it is a tool for the people who change TGOS, it needs a checkout and MangoHud, and an image change would have to ride a release. (5) A hand-written measurement in each record, without a tool: nobody can check it, and the same mistakes (a warm cache in one group, a different scene, a different driver) would return.
- **Consequences:** A tuning change can be refused for lack of a PHYSICAL record. Nothing that shipped before this is measured (KI-79). With 5 runs per group only large effects pass: the smallest p is 0.0079 against a threshold of 0.0125 for frame times. The hitch rule and the verdict thresholds are the project's own choices, written into every group, and can be changed by a later decision. Nothing was run on a PC with a graphics card.
- **Amended 2026-12-15 (E-128):** the first PC run had no monitor connected and was still labelled PHYSICAL by the harness. Rule 4 of [docs/game-performance-measurement.md](game-performance-measurement.md) now also asks, for a claim that players benefit, for a run with a monitor connected and the game's own presentation mode; that rule is the home of the requirement.
- **Evidence:** [docs/game-performance-measurement.md](game-performance-measurement.md), `bench/tests/test_gameperf.py`, [record](../evidence/fixes/gameperf-harness/README.md), [first PC run](../evidence/perf/2026-12-15-aa-vkcube/README.md).

### D-090

**No SELinux policy module for old Source engine games; the image keeps the base's SELinux as it is**

- **Status:** working default, recommended by the work on everyday annoyances. **It is still to be confirmed** and can be overruled; nothing is lost by waiting, because it changes no file of the image. It is listed in [roadmap.md](roadmap.md#what-has-to-be-done-by-hand).
- **Decided:** recommended and set as the working default on 2026-12-15 (the work on everyday annoyances; [E-115](../DEVELOPMENT.md)).
- **Context:** Bazzite's page of common gaming issues tells people whose old Source engine games (it names Left 4 Dead 2) have no sound or miss custom maps on community servers to build an SELinux module from the audit log
  (`ausearch -c 'hl2_linux' --raw | audit2allow -M my-hl2linux`, then `semodule -X 300 -i`); as a summarising tool reported the page, it warns that this is for advanced users and can break other components. One post says the denial is `execheap`; that MP3 decoding is the cause was not shown. A Copr project `kylegospo/hl2linux-selinux` (2023) packaged such a module for `hl2_linux`; its page was refused and its source was not read.
  In Fedora's policy a program in the person's own (unconfined) domain gets `execheap` only under the boolean `selinuxuser_execheap`. SELinux names domains, not programs, and the game runs in that domain, so a module built from its denial is
  probably the same permission as the boolean gives, for every program in the person's own domain (an inference, not seen on a PC; the policy read is Fedora's `rawhide`, not the base's 45.28). The recipe picks denials by the name of the process, which a process can change (general knowledge of `prctl(2)` and `ausearch(8)`, not tried here). The base already installs one module of its own
  (`ublue-os-selinux-workarounds`: `allow kernel_t self:process execmem;`, for a Linux 7.0 composefs problem); it does not cover this. openSUSE met a similar problem for Proton and Wine (another boolean, `selinuxuser_execmod`), rejected turning it on for everybody and enables it when the RPM of Steam or Lutris is installed; TGOS's base ships the Steam RPM, so the same rule would mean always on here
  ([sources](../evidence/fixes/everyday-decisions/README.md)). D-015 earlier refused an SELinux-based lock because the base's policy has permissive domains and `unconfined_t` may transition into any domain; this record is about another question (a grant for games), and a module for Epic's service would be another again.
- **Decision:** TGOS ships no SELinux module, no boolean change and no helper for this. Bazzite's recipe stays the person's own choice, and [docs/linux-annoyances.md](linux-annoyances.md) (section C) says what it probably grants and why the name match
  may not be a safe selector. SELinux stays enforcing and as the base has it (TGOS-K-7 reports the mode only, not modules or booleans, so a module that a person adds is invisible to TGOS's checks). Bazzite's recipe is **[UNTESTED]** on TGOS: whether a local module survives an update was not looked at.
- **Rejected alternatives and why:** (1) A module in the image: every TGOS PC would probably allow `execheap` for the person's programs (the inference above), for the sound of old games (Bazzite's page names one); what exactly to allow could be seen only with the denial on a PC. (2) An opt-in `ujust` recipe
  that installs a fixed, reviewed module (not built from the log): installing a module writes below `/etc/selinux` as root, which D-050 refused for a trade-off of one person, and the person who opts in would probably still get the wide grant. (3) The boolean
  `selinuxuser_execheap` on by default: the same loosening, for everybody. (4) A module that grants `execheap` only to a type given to the game's files: narrower than the boolean in principle, but it needs a file-label rule for each library folder and a transition rule, and nobody has tried it here; it is the first thing to look at if these games are to be supported.
- **Consequences:** On a TGOS PC those games may have no sound or custom maps on community servers (per Bazzite's page; that they otherwise start and play was not shown; KI-120). Nothing was run on a PC. **What would change it:** a PC run that keeps the `ausearch` and `audit2allow`
  output and shows a rule that is narrower than the boolean, and a decision to support these games. Then option 2 or 4, with a new record and an independent review first.
- **Evidence:** [record](../evidence/fixes/everyday-decisions/README.md), [docs/linux-annoyances.md](linux-annoyances.md) (section C).

### D-091

**The `game-performance` stand-in, three defaults that give something up, no DualSense rule and no NVIDIA cleanup variable stay as they are**

- **Status:** working default, recommended by the work on everyday annoyances. **These points are still to be confirmed** and each can be overruled; a point that is overruled gets its own new record and this one becomes partly superseded. It confirms [D-052](#d-052) and [D-053](#d-053) and adds no file to the image. It is listed in [roadmap.md](roadmap.md#what-has-to-be-done-by-hand).
- **Decided:** recommended and set as the working default on 2026-12-15 (the work on everyday annoyances; [E-115](../DEVELOPMENT.md)).
- **Context:** D-050 says a default is for a complaint where the cost is small and the same for everybody. Three defaults of the image give up a function or information (the larger shader cache, item 3, costs disk space and is not counted here): Wi-Fi power saving off (a laptop on battery uses a little more power; [E-086](../DEVELOPMENT.md), item 4),
  `hostname-mode=none` (the router no longer names the PC, and two TGOS PCs on one network share the name `tgos` until one is renamed; item 5), and the core dump cut at 2 GiB (a crash of a program over 2 GiB has no stack trace; D-052).
  The `game-performance` stand-in (D-053) rests on one forum thread in which a mistyped copy of the line stopped a game; no report of the CachyOS line itself failing on Bazzite was found. No udev rule keeps the DualSense touchpad from moving the pointer
  (the base installs `ds-inhibit`; what it does outside Steam was not read). `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP` is not set, because it lets NVIDIA's shader cache grow without a limit, and a commenter on Steam's issue tracker (kisak-valve; the page does not state a role) says that Steam sets it for the games it starts (not checked on a PC).
- **Decision:** (1) The three defaults stay defaults; each has a one-file way back (a file of the same name in `/etc/NetworkManager/conf.d` with `wifi.powersave = 3`; a file of the same name there with `hostname-mode=default`, or `hostnamectl set-hostname`; a file of the same name in `/etc/systemd/coredump.conf.d`).
  If one has to go, it is the core limit: the least evidence, and the only cost that is a loss of information. (2) The stand-in stays as built and does not hold a power profile until a measurement (D-054) shows on a PC that a profile changes frame times.
  (3) No udev rule for the DualSense touchpad until `ds-inhibit` is read and checked on a PC (KI-77 c). *Read on 2026-12-16 (E-119):* it switches off the touchpad's kernel input device only while Steam holds the controller, then for every program that reads it through the kernel, and never with Steam closed. The rule stays out: it would take the touchpad from people who use it as a pointer, and the reports the research found since 2025 are about other cases (Steam's gamescope session, Bluetooth polling) or were closed without an answer; it is still not checked with a controller. (4) NVIDIA's cleanup variable stays unset. Whether it matters is for `bench/gameperf.py compare --vary env:__GL_SHADER_DISK_CACHE_SKIP_CLEANUP` on an NVIDIA PC, with a cache that reaches its size limit (not `stalls`, which compares a cold cache with a warm one; that NVIDIA's driver honours the cold-cache variables was not tried, KI-79 b). **[UNTESTED]**
- **Rejected alternatives and why:** (1) Moving the three defaults to opt-in files in the person's home (D-050's other branch): the helper writes only below the person's own settings folder, and these three are system settings (NetworkManager, systemd) that a user file does not reach;
  an opt-in recipe that writes `/etc` was refused in D-050. (2) Dropping the stand-in: the pasted line would then probably stop the game, as a missing `gamemoderun` does on Bazzite (Bazzite's page; by analogy, and how many people paste the line is not known, KI-78 a); the cost of keeping it is one short script. (3) A stand-in that holds the profile through tuned-ppd: it changes TuneD's profile
  and nobody has shown that a profile makes a game faster. (4) A libinput-ignore rule and the cleanup variable for everybody: each would be permanent for people it may harm, for a gap that was not shown.
- **Consequences:** All of it is UNIT; whether the defaults help or cost anything on a PC is not shown ([KI-79](known-issues.md), h). Look at it again when a PC run shows a problem with one default, when the base ships `game-performance` or `powerprofilesctl`,
  or when a measurement shows a profile or the cleanup variable matters.
- **Evidence:** [record](../evidence/fixes/everyday-decisions/README.md), [docs/linux-annoyances.md](linux-annoyances.md) (items 3, 4, 5, 14, 15 and "Already handled by the base").

### D-080

**Microsoft's 2023 Secure Boot certificates in the firmware are shown, not judged, and counted only by their exact bytes**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-105).
- **Context:** Microsoft's Secure Boot certificates of 2011 expired in 2026: KEK CA 2011 on 2026-06-24, UEFI CA 2011 on 2026-06-27 and
  Windows Production PCA 2011 on 2026-10-19 ([Microsoft KB5062710](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e)).
  Firmware does not check expiry dates, so TGOS's shim keeps starting. It is Fedora 45's shim-x64 16.1-7 and carries one signature under
  each of UEFI CA 2011 and UEFI CA 2023 (`tests/fixtures/shim`, read by a test). But since 2026-06-26 Microsoft returns only binaries signed
  with the 2023 UEFI CA ([Microsoft's signing article, "Update 6/26/26"](https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-submitters-need-to-kn/4455787)),
  so a future shim starts only where db holds Microsoft UEFI CA 2023. Microsoft also writes that PCs without the 2023 KEK "lose the ability
  to install Secure Boot security updates after June 2026" ([Microsoft](https://techcommunity.microsoft.com/blog/windows-itpro-blog/act-now-securpire-in-june-2026/4426856)).
  `TGOS-FW-1` and `WIN-1` ([requirements matrix](requirements-matrix.md)) asked for this check; nothing in TGOS read the firmware's
  lists before.
- **Decision:** `src/tgos/status/sbcerts.py` reads PK, KEK, db, SecureBoot and SetupMode from efivarfs and names which of Microsoft's
  seven certificates (the three of 2011, the four of 2023) are in KEK and db. A certificate counts only when its DER bytes are exactly
  Microsoft's file: their SHA-256 values come from Microsoft's PKI repository and are byte-identical in `microsoft/secureboot_objects`
  ([fetch log](../evidence/secureboot-certs/fetch-2026-12-15.txt)). A missing Microsoft UEFI CA 2023 or KEK 2K CA 2023 is a warning;
  a missing Windows UEFI CA 2023 or Option ROM UEFI CA 2023 is information. `tgos status`, the dashboard and the Windows pre-check show
  it. The Windows pre-check reads the lists from the firmware's measurement log of this start and Windows' own state of the update
  (`UEFICA2023Status`, [KB5068202](https://support.microsoft.com/en-us/kb/5068202)). Nothing of it changes a check, the verdict or an
  exit code (as D-047 and D-048).
- **Rejected alternatives and why:** (1) Matching certificates by subject name: a name can be copied, and the repository matches keys
  by bytes, never by name (`data/wellknown-keys/`). (2) Counting the 2023 certificates in the verdict: Epic has not said whether it
  requires them, and the Secure Boot policy files belong to the security audit's work. TGOS's own shim starts with either certificate.
  (3) Installing the certificates from TGOS: a change of db or KEK changes PCR 7, can make Windows with BitLocker ask for its recovery
  key, and the KEK needs the PC maker's signature. Windows Update, the maker's BIOS and fwupd do it; TGOS only says so. (4) Naming the
  other entries of KEK and db: they are the PC maker's or owner's certificates and could identify the PC; they are counted, not named.
  (5) Reading dbx as well: the revocation of a Microsoft certificate in dbx is not part of this record (KI-73).
- **Consequences:** `tgos status` reads five more EFI variables, up to 256 KiB each. The texts advise Windows Update, a BIOS update or
  `fwupdmgr update`; none of these was tried on a TGOS PC (**[UNTESTED]**). What a card does whose option ROM carries only the 2023
  signature is inferred from how Secure Boot works, not seen. The limits are in [KI-73](known-issues.md).
- **Evidence:** `tests/test_secure_boot_certs.py`, [record](../evidence/secureboot-certs/README.md),
  [review](../evidence/secureboot-certs/review/REPORT.md).

### D-081

**The firmware's dbx is compared with Microsoft's signed updates, the optional revocations kept apart, and shown, not judged**

- **Status:** accepted. The firmware's dbx is still shown, not judged. Microsoft's list itself (`dbxlist.py`) is used
  by the verdict too since [D-078](#d-078): a PCR 2 or PCR 4 measurement on it fails K-1.
- **Decided:** 2026-12-15 (E-106).
- **Context:** dbx is the firmware's list of revoked boot programs and certificates. A PC whose dbx lacks Microsoft's revocations still
  starts signed boot loaders with known flaws, which bootkits such as BlackLotus use to get around Secure Boot. `TGOS-SB-4` and `WIN-6`
  ([requirements matrix](requirements-matrix.md)) ask for current revocations; TGOS read only whether dbx is empty (SB-1), and D-080 left dbx
  out (KI-73). Microsoft publishes its list in `microsoft/secureboot_objects` (`dbx_info_msft_latest.json`): 445 Authenticode hashes for
  x64, of which it marks 154 `isOptional`, and the certificate Windows Production PCA 2011, revoked for CVE-2023-24932. Its signed dbx
  updates for x64 carry exactly the other 291 hashes (`dbx_x64.efiauth2`, read by a test); the optional ones come only with the optional
  update that revokes PCA 2011 as a whole and can stop old Windows boot media.
- **Decision:** `src/tgos/status/sbcerts.py` reads dbx too and compares it with a copy of Microsoft's list (`src/tgos/status/dbxlist.py`,
  made by `tools/gen-dbx-list.py` from a pinned commit and SHA-256). A missing one of the 291 is a warning (`DBX-OLD`), with the dates
  Microsoft added the missing ones; the optional ones are counted and never warned about; Microsoft's certificates in dbx are named by their
  exact bytes, and Microsoft UEFI CA 2011 or 2023 there is a warning (`DBX-UEFI-CA`), because in EDK2's source one forbidden signature is
  enough to refuse an image and TGOS's shim carries one under each. Only on 64-bit x86 firmware; no notes inside a virtual machine.
  `tgos status`, the dashboard and the Windows pre-check show it, as D-080. Nothing of it changes a check, the verdict or an exit code.
- **Rejected alternatives and why:** (1) All 445 hashes as required: a PC with every standard update from Microsoft would get a warning
  that neither Windows Update nor fwupd clears (the review's finding 1). (2) "Complete up to a date" (the newest date whose hashes are all
  there), as a single number: one missing hash in an old batch would hide behind newer ones, so the missing ones are counted per date. (3)
  Comparing by fwupd's version number of dbx: it needs fwupd's own tables, and TGOS does not run fwupd. (4) Putting dbx into the verdict:
  Epic has not said that it requires current revocations, and the Secure Boot policy files belong to the security audit's work. (5)
  Updating dbx from TGOS: it changes PCR 7, can make Windows with BitLocker ask for its recovery key, and a wrong revocation can stop a
  system from starting; Windows Update, fwupd and the maker's BIOS do it. (6) Naming the other entries: they are the maker's or owner's and
  could identify the PC; they are counted.
- **Consequences:** `tgos status` reads one more EFI variable (up to 256 KiB) and `fw_platform_size`. The data must be refreshed when
  Microsoft adds revocations: change `COMMIT` and `JSON_SHA256` in the generator, copy the new file into the fixtures and run it. Until then
  newer revocations are counted as other entries. The advice (Windows Update, `fwupdmgr update`, a BIOS update) and the inference about
  EDK2-based firmware were not tried (**[UNTESTED]**). The limits are in [KI-74](known-issues.md).
- **Evidence:** `tests/test_secure_boot_dbx.py`, [record](../evidence/secureboot-dbx/README.md),
  [review](../evidence/secureboot-dbx/review-REPORT.md).

### D-085

**A person goes back from a bad update with one command, and only the version left is skipped**

- **Status:** accepted. It adds to [D-036](#d-036) and changes none of it.
- **Decided:** 2026-12-15 ([E-170](../DEVELOPMENT.md)).
- **Context:** When a new version causes trouble that greenboot's health check does not see (a game that crashes, a black screen, a
  device that stops working), the way back in [install-and-recovery.md](install-and-recovery.md) §6 was: the previous version from the
  boot menu, `ujust tgos-updates hold`, a restart. A newcomer has to know the `ostree:1` entries, and Bazzite's rollback button only
  explains this way in TGOS. `hold` then stops every later version, security fixes included, until the person runs `ujust tgos-updates`
  again. Without `hold`, the next daily update loads the bad version again, because D-036 notes only greenboot's own way back.
- **Decision:** `ujust tgos-updates back` starts `tgos-failed-updates back`. It looks at two versions: the running one, and the one that
  starts next if that is another, else the next older entry with another image. Of the two, the newer TGOS version (by the number in
  rpm-ostree's `version`, `45.YYYYMMDD-tgos.X.Y.Z`) is left and the older one kept: `back` never goes forward. It names both and asks;
  then, as root through `pkexec`, it puts the older one first in the boot menu if it is not first yet (`ostree admin set-default`, the
  call `ujust tgos-updates` already uses; a loaded copy of the newer one is dropped by the same call, because ostree drops a loaded
  deployment that is not first), checks the result, and puts the newer one on D-036's list with `"by": "user"`. If the older one runs,
  no restart is needed. It changes nothing, and says why, while an update runs (an rpm-ostree transaction, or one of the updaters' units
  `uupd`, `uupd-manual` and `bootc-fetch-apply-updates`: bootc's update is no rpm-ostree transaction, but it holds ostree's lock, and
  `ostree admin` would wait for it and then use an old index), when another update is loaded for the next start, when the two versions
  follow different addresses (going back would change where updates come from: a held version, the developer builds, the other image),
  when the two numbers are equal or missing (two developer builds of one version, or a version that is not TGOS's), when the older one
  is itself on the list, and without a digest. Right before the call it reads the status and plans again, and acts only if the plan is
  the same. Such an entry stays when that version is
  started once from the boot menu, and comes off when it starts as the next start (after `sudo bootc upgrade` by hand in the older one).
  The daily update removes a loaded copy of a listed version with `rpm-ostree cleanup --pending` only when the running version starts
  next, as before; otherwise with the same ostree call, because rpm-ostree's cleanup removes every deployment before the running one,
  the older version included; that removal reads the status itself right before, and `after` runs one at a time (a lock in
  `/run/tgos`), because the same call on an old list would move another entry. When an update at a shutdown could not be checked (the
  gap of KI-55 on the bootc path; since [D-086](#d-086) only when bootc cannot tell either), a note in `/var/lib/tgos` keeps a person's
  entry at the next start, once. Bazzite's rollback helper
  and the terminal tip name `back`. `image/build/rollback-check.py` lists the
  program as TGOS's own place that changes the next start.
- **Rejected alternatives and why:** (1) Keep `hold` as the advice: it stops security fixes for as long as the person forgets to end it.
  (2) Make Bazzite's rollback button (`brh rollback -y && reboot`, the Portal) run `back`: the Portal restarts right after it without a
  question, and the third review of 0.1.6 (F1) made that button explain instead of act; that stays. (3) Note every choice of an older
  entry in the boot menu as a skipped version (from greenboot's "GRUB kernel fallback detected" line): D-036 (4) rejected that, because
  a person who picked the older entry may only have wanted to look. `back` is the person saying so. (4) `bootc rollback` or `rpm-ostree
  rollback` instead of `ostree admin set-default`: bootc refuses when the other version has local rpm-ostree changes, and rpm-ostree's
  rollback picks the entry after the running one, which is the wrong one when a third version is there (the fourth review, read with
  the real programs; fixed in `ujust tgos-updates` for 0.1.7, E-057). (5) The commit time to tell the newer version (the first draft):
  TGOS images carry their Bazzite base's date, so versions on one base have the same time, a later version on an older base an earlier
  one, and on a PC with local rpm-ostree changes the time is when the PC made the commit (independent review, R-2; read in ostree-ext's
  source, not seen). (6) "The running version when it starts next" as the one to leave (the first draft): after greenboot's way back, a
  choice of the older entry on the first start after an update (greenboot makes it permanent), `hold` or a rollback, the running version
  is the older one, and `back` went forward (review, R-1). (7) `rpm-ostree cleanup --pending` to drop a loaded copy (the first draft):
  it also removes the version that starts next when the running one is not first (review, R-3; read in rpm-ostree's source). (8) Skip by
  version number: every developer build has the same number, and a digest names exactly one image. (9) End the skip at any healthy start,
  as for greenboot's entries: a person who left a version did not leave it for a failed health check, and a start from the boot menu to
  look at it again would end the skip.
- **Consequences:** The skip lasts until a newer version is published or the person loads that version by hand; if the project moves
  `stable` back to a version on the list (D-028), this PC does not take it (as in D-036). Developer builds of one version cannot use
  `back`; `hold` stays for them. Going back to an existing version means its own `/etc`: system settings changed since the update (a
  password, a Wi-Fi network for all users) are as they were, and the question says so. An update that starts between the last look
  and the `ostree` call can still move the index; the result is checked and reported (with what starts next), not undone. *Later: that gap is as long as another program holds ostree's lock, up to 120 s ([D-376](#d-376)).* `back` looks
  at two versions only; going back further takes the boot menu and `hold`. Until this lands in a
  release, 0.1.8 and older keep the old way, and the documents say so. UNIT only: no VM or PC has run it. *Later, 2026-12-15:* one
  VIRTUAL run of `lab/updates-back-test.sh` (E-170, [record](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15)): 81 of 84 checks
  ok. Open: the answer echoed from a pipe comes after pkexec's line in a log (low), and [KI-116](known-issues.md) (high), which can
  undo `back` after a shutdown during the daily update. Not run on a PC. *Later, 2026-12-15:* both are fixed on `dev` (E-178, D-089)
  and passed in a second VM run (E-201, VIRTUAL, 88 of 88 checks, [record](../evidence/fixes/updates-back/e201/README.md)); on the rpm-ostree path at a shutdown D-089 held for a version that greenboot took back (E-202, VIRTUAL,
  [record](../evidence/fixes/rpmostree-shutdown/README.md)); a version left with `back` was not run there.
- **Evidence:** `tests/test_failed_updates.py`, `tests/test_update_source.py`, [record](../evidence/fixes/updates-back/README.md),
  [first review](../evidence/fixes/updates-back/review.md), [second review](../evidence/fixes/updates-back/review-2.md).

### D-086

**At a shutdown without rpm-ostree's service, bootc says what was loaded, and ostree keeps a listed version out of the boot menu**

- **Status:** accepted. It closes the gap that [D-061](#d-061) left open; D-036's removal changes only at such a shutdown.
- **Decided:** 2026-12-15 ([E-173](../DEVELOPMENT.md)).
- **Context:** uupd updates with `bootc upgrade` when bootc's status calls the PC compatible (no local rpm-ostree changes; uupd's
  `drv/system/system.go`), inside its own process and without rpm-ostree's service. That service ends 60 s after its last use, and
  systemd refuses to start it while the PC shuts down (inferred from its source, not seen): a start that would replace the shutdown's
  queued, irreversible job is "destructive" (`src/core/transaction.c`), and `rpm-ostreed.service` keeps the default
  `Conflicts=shutdown.target`. So when the PC
  shut down after bootc had loaded a listed version and while uupd still ran, `after` could not ask what was loaded, and ostree wrote
  the version into the boot menu: it started once more. For a version a person left with `back`, a note ([D-085](#d-085)) kept the
  skip.
- **Decision:** when rpm-ostree's service cannot be asked at a shutdown and `systemctl is-active rpm-ostreed.service` says `inactive`
  or `failed`, `after` asks bootc (`bootc status --format=json`; bootc reads ostree itself, and uupd reads the same
  `.status.staged.image.imageDigest`). If the loaded deployment's digest is listed and was not loaded before the update, `after` writes D-085's note and
  runs `ostree admin lock-finalization` (ostree 2023.8 and later), which needs no service but takes ostree's lock (60 s at most).
  `ostree-finalize-staged.service` stops after the updater and then writes nothing into the boot menu; the next start runs what would
  have started without the update. The lock is checked: bootc must still name the same deployment (else the lock is taken back with
  `--unlock`, because it may have landed on another one) and say it is locked (`downloadOnly`); an older bootc does not say it, and
  then ostree's mark in `/run/ostree/staged-deployment-locked` counts. The note is written also when the lock holds, until a VM shows
  the lock at a real shutdown: if the version started after all, a person's skip would otherwise end. All waits together end within
  230 s, inside the updaters' `TimeoutStopSec=600`. When bootc cannot tell (an error,
  a deployment with local rpm-ostree changes, which bootc shows without an image, anything that is not a whole digest), when the
  service may still run (any state but `inactive` and `failed`), or when the lock cannot be set or checked, it stays as before: the journal says so, and D-085's note is
  written.
- **Rejected alternatives and why:**
  1. Start rpm-ostree's service at the shutdown: systemd refuses it (above).
  2. Write ostree's mark in `/run` directly: it is ostree's private path (`ostree-sysroot-private.h`). The command writes it and the
     mark in the loaded deployment's own data, and it is ostree's interface.
  3. Use bootc's answer also while rpm-ostree's service still runs and only the bus is gone: the service could load an update after
     bootc was asked, so "nothing listed is loaded" would not be sure.
  4. Lock every update loaded at a shutdown ([D-061](#d-061)'s alternative 2 without the digest): it drops good updates.
  5. Read the digest from ostree's commit metadata (`ostree show`): bootc and uupd already read it from bootc's status, and a third way
     to read it would be one more place to keep right.
- **Consequences:** a listed version that bootc loaded right before a shutdown no longer starts once more. The next daily update loads
  it again (or a newer version) and removes it the usual way. ostree removes the unfinalized deployment's files at its next cleanup.
  The rpm-ostree path keeps D-061's wait. UNIT only: read in ostree's, bootc's, uupd's, systemd's and rpm-ostree's source
  ([source.txt](../evidence/fixes/bootc-shutdown/source.txt)). *Found on 2026-12-15 (E-177):* greenboot's trigger names the locked
  deployment as the next start all the same, and at the next start greenboot runs `bootc rollback` ([KI-116](known-issues.md)).
  *Later, 2026-12-15:* case 7 of E-170's lab run saw the lock hold at a real shutdown (VIRTUAL): ostree wrote nothing, and the next
  start ran the older version. greenboot then ran `bootc rollback`, which made the kept-out version the next start (KI-116, high).
  *Amended by [D-089](#d-089) (E-178):* before greenboot's check, TGOS clears greenboot's trigger when the running deployment is the
  default one; the lock itself stays. Never seen on a PC.
  *Later (E-503, UNIT; at three shutdowns of a VM, E-507, VIRTUAL):* a deployment with added packages, which bootc shows without an image, is covered too. bootc names its commit. That commit carries the image's
  digest (`ostree.manifest-digest`) when the image has all that was asked for; otherwise its parent does, which is the image's own commit. `ostree show` prints it:
  alternative 5, only where bootc cannot say it. All waits together end within 410 s then. Two gaps stay on the rpm-ostree path: `ostree admin set-default` waits up to 120 s for ostree's lock and uses the index it was given,
  and `ostree admin pin` in `tgos-keep-version` waits 20 s.
- **Evidence:** `tests/test_failed_updates.py`, [record](../evidence/fixes/bootc-shutdown/README.md),
  [lab run](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15).

### D-087

**A flag that a later Anaconda renames loses the kernel-key pages, but keeps the page for a missing password**

- **Status:** accepted.
- **Decided:** 2026-12-15 ([E-174](../DEVELOPMENT.md)), for KI-52.
- **Context:** TGOS's installer add-ons read Anaconda's flags `automatedInstall` and `ksprompt` while their pages are loaded or put into
  the list. Anaconda catches only `ImportError` while it loads them and nothing while it reads `completed` to make its list, and its
  `Flags` is a dataclass with slots, so a renamed flag would raise `AttributeError` and stop the installer at its start. The flags are read with a default instead, and the default decides what a page
  does when the flag is missing.
- **Decision:** for the pages about the kernel key (graphical and text), a missing flag counts as an automatic installation: the page is
  left out, as with every other fault in them. For the text page that asks for a missing password (KI-07), a missing flag counts as a
  person being there: the page stays in the list. It leaves by itself, unseen, when every user has a password, and asks for one when a
  user has none (any user with a name, as before).
- **Rejected alternatives and why:** (1) The same default for all three pages: "left out" would let a user without a password through in
  text mode, which KI-07's fix exists to stop; "kept" would make the kernel-key text page wait before every automatic
  installation. (2) Catch `AttributeError` around the class body: the graphical page's `postForHub` is read when Python makes the class,
  where a `try` around one name is no clearer than `getattr`.
- **Consequences:** under such an Anaconda, an automatic installation with a user without a password (any user with a name, also one
  that is not an administrator) waits at the password page; an
  installation by a person shows no blue-screen answers (the guide still has them, §7.2). UNIT only; with Anaconda 45.30 both flags
  exist and nothing changes.
- **Evidence:** `tests/test_installer.py`, [record](../evidence/fixes/anaconda-flags/README.md).

### D-088

**A take-back version gets a date no older than the bad version's, through a date floor in `lab/bases.sh`**

- **Status:** accepted.
- **Decided:** 2026-12-15 ([E-176](../DEVELOPMENT.md)), for KI-09. The change in `lab/image-build.sh` was accepted for the release on the
  condition that a build without the floor stays byte-identical.
- **Context:** A PC with local rpm-ostree changes is updated by rpm-ostree, which refuses an image whose date is older than the one it
  runs ("chronologically older"; E-055, and for 0.1.8 E-145). That date is the image's `created` field (ostree-ext takes the manifest's
  `org.opencontainers.image.created` annotation if there is one, else the configuration's `created`: `timestamp_of_manifest_or_config` in
  bootc's `crates/ostree-ext/src/container/store.rs`; ostree accepts a later or an equal date: `_ostree_compare_timestamps` in
  `src/libostree/ostree-core.c`; both read on 2026-12-15). `lab/image-build.sh` sets both to the Bazzite base's creation time
  (`SOURCE_DATE_EPOCH`; buildah writes the annotation with the same time by default), so that versions on one base never refuse each other
  and the build is reproducible. The two bases of a version have dates of their own: 0.1.8's desktop image is dated
  2026-12-07T04:43:55Z, its NVIDIA image 2026-12-07T04:44:02Z. 0.1.8 is on a newer base than
  0.1.7. If it turns out bad, neither moving `stable` back to 0.1.7 nor 0.1.7's code built again on its own base reaches such PCs.
- **Decision:** `lab/bases.sh` has `IMAGE_DATE_FLOOR`, empty by default. Set to a UTC date like `2026-12-07T04:43:55Z`, `lab/image-build.sh`
  uses it as `SOURCE_DATE_EPOCH` where it is later than the base's date, and otherwise the base's date. A take-back version that goes back to
  an older base sets it to the later of the bad version's two dates (desktop and NVIDIA), as `skopeo inspect` names them; with the desktop's
  date alone the NVIDIA image would still be seconds older than the bad one, and refused. The floor stays until a base newer than it comes, because a
  later version on the older base would otherwise be refused in the same way. It is read only from the repository, never from the
  environment, so the lab and GitHub build the same image. A value that is not such a date, or a date later than the build, stops the build.
- **Rejected alternatives and why:** (1) The release date as every image's date (as `TGOS_RELEASED` is for the label): then every
  take-back would be refused, also within one base (E-055 rejected it for that reason). (2) An input of the workflow on GitHub: the lab would
  not know it, GitHub's build would not match the tested digest, and nothing would be signed. (3) `rpm-ostree upgrade --allow-downgrade` in
  the daily update of every PC: it would make every such PC take an older version without a word, which the date check exists to
  stop for these PCs. (4) Only the advice to build a take-back on the bad version's base: it does not help when the base itself is
  what is bad.
- **Consequences:** Without the floor, nothing changes: the same calls of podman and skopeo, and on GitHub the same digests
  ([record](../evidence/fixes/take-back-date/README.md)). With it, the image's date is later than its base's, and `rpm-ostree status`
  shows that date next to the version. A take-back version is still a new version with its own number and its own release run. That a
  PC with local changes takes such a version was not tried in a VM [UNTESTED]; it rests on the source above and on the same-date case of
  E-055, which rpm-ostree took. *Later, 2026-12-15:* seen in a VM (E-200, VIRTUAL, [record](../evidence/M5/0.1.8/layered-update-0.1.7-floor/README.md)). A 0.1.7 with a layered
  package, on 0.1.8, took a rebuild of 0.1.7 on its own older base, dated with 0.1.8's later image date. Its daily update loaded it
  without `--allow-downgrade`, after the lab had cleared uupd's failed state from the refused runs (`systemctl reset-failed`), and
  after the restart it ran 0.1.7 with its package. Not shown: the NVIDIA image, a release through GitHub, a PC, and the next day's
  timer run without `reset-failed`. One floor serves both images, so the person who sets it must take the later date; the build cannot check
  that, because it does not know the bad version's dates. An independent review found that gap before the record was written
  ([review](../evidence/fixes/take-back-date/review.md)).
- **Evidence:** `tests/test_image_date_floor.py`, [record](../evidence/fixes/take-back-date/README.md).

### D-089

**Before greenboot's check, TGOS clears greenboot's update trigger when the update it names never reached the boot menu (amends D-086)**

- **Status:** accepted.
- **Decided:** 2026-12-15 ([E-178](../DEVELOPMENT.md)), for KI-116: found in greenboot's source by the independent review of E-177 and
  seen in case 7 of E-170's lab run (VIRTUAL, where it was first filed as KI-94).
- **Context:** At every shutdown with a loaded (staged) update, greenboot 0.16.4 to 0.16.7 writes `greenboot_next_deployment_id` (the
  update's id) and `fallback=1` into GRUB's environment. Its unit `greenboot-set-rollback-trigger.service` does not look at whether ostree
  will write the update into the boot menu. At the next start, before its checks, greenboot compares the running deployment with that
  id; when they differ it takes the start for GRUB's fallback and makes it permanent with bootc's or rpm-ostree's own way back, a swap of
  the first two entries ([record](../evidence/fixes/boot-counting/README.md), facts 5 and 6). After a real fallback the running version
  is entry 1, and the swap keeps it. When the update never reached the boot menu, the running version is the default one already, and
  the swap makes the boot menu's other entry the next start. D-086 creates that state on purpose: at a shutdown on the bootc path,
  `tgos-failed-updates after` has ostree keep a listed version out of the boot menu (`ostree admin lock-finalization`). E-170's lab run
  saw the result after `back`: the other entry was the version the person had left, and it became the next start
  ([journal](../evidence/fixes/updates-back/greenboot-journal.txt)). The same can follow D-061's removal of a loaded listed version at a
  shutdown on the rpm-ostree path: in the lab's journal greenboot's trigger ran a second before TGOS's `after`, and nothing orders the
  two. bootc's `--download-only` and a failed finalization leave the same state. greenboot's `main` (unreleased on 2026-12-15) tells this
  case apart (`BootState::UnfinalizedUpdate`: the running deployment is the default one) and only clears the two variables.
- **Decision:** a drop-in of `greenboot-healthcheck.service` (`20-tgos-unfinalized.conf`) runs `tgos-failed-updates unfinalized` as
  `ExecStartPre=-`, before greenboot and after `tgos-bootentries.service` (which may rewrite GRUB's environment at the start). It does what
  greenboot's `main` does. When the trigger names another deployment than the running one, and the running one is the default one, it
  clears `greenboot_next_deployment_id` and `fallback` with `grub2-editenv` and says so in greenboot's journal. It names deployments and
  asks for the order the way greenboot does: the image digest and bootc's `rollbackQueued` where bootc names the running image, otherwise
  rpm-ostree's checksum and its first entry that is not a loaded update. While greenboot counts failed starts (`boot_counter` is set) it
  leaves the trigger: greenboot goes back at the end of the count only while its trigger is set, and its fallback step then goes back at
  once, as before (independent review of E-178, F1; greenboot's `main` clears the trigger there too). It makes a read-only `/boot`
  writable for the write with greenboot's own commands, in greenboot's unit. Anything it cannot tell, or a command that fails, leaves the
  trigger as it is, and greenboot then does what it did before. D-086's lock and D-061's removal stay as they are.
- **Rejected alternatives and why:** (1) Clear the trigger at the shutdown, right after the lock or the removal: nothing orders
  greenboot's trigger unit after the updater, so the trigger may be written after the clear, and /boot would have to be written at a
  shutdown; it would not cover bootc's `--download-only` or a failed finalization either. (2) Undo greenboot's way back afterwards, in
  `record` (the lab run's analysis): greenboot would still log a GRUB fallback and act first, and TGOS would have to tell its own
  shutdown from a real fallback by a note. (3) Wait for a greenboot with `UnfinalizedUpdate`: it is not released, and the image accepts
  only 0.16.4 to 0.16.7. (4) Drop D-086's lock: a listed version would then start once more after such a shutdown. (5) Clear the trigger
  only for a version on TGOS's list: the swap is as wrong after `--download-only`.
- **Consequences:** a version that never reached the boot menu no longer makes greenboot start the boot menu's other entry. A real GRUB
  fallback, a choice of entry 1 in the boot menu, and a start while greenboot counts failed starts are left to greenboot, as before. When
  greenboot's own fix arrives, both do the same, and the first one to run leaves the second nothing to do. `remount,rw` makes the /boot
  file system writable outside the unit too, as greenboot's own step does at every start; this adds nothing to that. UNIT only: case 7
  of `lab/updates-back-test.sh` checks it in a VM and has not been run with the fix. *Later, 2026-12-15:* it has (E-201, VIRTUAL,
  [record](../evidence/fixes/updates-back/e201/README.md)). TGOS cleared greenboot's trigger at the start after the locked shutdown, greenboot did not take that start for
  GRUB's fallback, and after one more restart the older version still ran. Not on a PC. On the rpm-ostree path, with a package layered,
  the same held for a version that greenboot took back (E-202, VIRTUAL, [record](../evidence/fixes/rpmostree-shutdown/README.md)); there
  0.1.8, without the fix, made the failed version the default again. A version left with `back` was not run there. A PC with a deployment of another stateroot first in
  the boot menu is handled as greenboot's `main` handles it: bootc compares only deployments of the running one's stateroot.
- **Evidence:** `tests/test_unfinalized_trigger.py`, [record](../evidence/fixes/unfinalized-trigger/README.md),
  [review](../evidence/fixes/unfinalized-trigger/review.md).

### D-110

**At the login, one desktop notice says that greenboot took an update back, or that GRUB started the previous version instead of it**

- **Status:** accepted. Amended by [D-156](#d-156) (2026-12-22): the notices open the dashboard's page Updates, and an update is told too.
- **Decided:** 2026-12-15 ([E-222](../DEVELOPMENT.md)).
- **Context:** greenboot takes a new version back by itself after failed start-up health checks. When GRUB starts another
  version than the loaded update, greenboot makes that start permanent. It tells the person of either only in
  `/etc/motd.d/boot-status`, which a terminal's login shell shows and a desktop does not
  ([sources](../evidence/fixes/boot-counting/sources/)). D-036's list keeps the daily update from loading a failed version
  again, and its journal line is not seen on a desktop either. A player sees an update that did not arrive, and nothing says
  why. In KI-115's case (an update whose kernel this PC does not trust) that repeats after every update, and the start in
  which GRUB falls back is also `not_met`.
- **Decision:**
  - `tgos-failed-updates record` (greenboot's green.d, after every healthy start) writes `/run/tgos/update-notice.json`.
    It holds this start's boot id, one of four kinds (`went_back`, `went_back_unlisted`, `not_started`, `none`) and TGOS's
    numbers of the two versions.
  - Updates are said to skip the version only when it is on the list on disk (`went_back`).
  - The GRUB case is told with both causes, a version that could not start or a choice in the boot menu, because nothing
    in `record` can tell them apart. It is still not put on the list (D-036).
  - A second XDG autostart entry, `org.tgos.UpdateNotice.desktop`, runs `tgos-dashboard --update-notice`. It waits up to
    600 s for the note and uses it only if root alone could have written it and it names this start.
  - It shows one notice with no button, once per start and login (its own mark beside D-062's). For `not_started` the
    notice points to section 7.2 of the guide for "bad shim signature", and to `ujust tgos-updates back`, which says what
    it will do and asks first.
  - Wording and the independent review: [record](../evidence/fixes/update-notice/README.md).
- **Rejected alternatives and why:**
  1. The same process as the status notice (D-062): that one waits up to 30 minutes for a click on its notice, and waiting
     for both files in one process would delay the status notice whenever greenboot does not run.
  2. A button that opens the dashboard: the dashboard shows nothing about updates.
  3. Telling the GRUB case apart by GRUB's measurements (two kernel loads in PCR 8, KI-115): that reads the TPM's event log,
     which belongs to the verdict's code, for a notice; and a choice in the boot menu would still need its own words.
  4. Putting the GRUB case on the skip list: a person who chose the older version in the boot menu has not seen the new one
     fail (D-036).
  5. A notice from the root service itself: a system service has no desktop session (D-062, alternative 2).
- **Consequences:**
  - The notice says "this start"; like D-062's notice, it comes again at the next login of the same start.
  - XDG autostart does not run in the gamescope (Steam) session, so a player who only uses that session is not told.
  - Without a note (greenboot not run, a failed health check, or `record` stopped by an error) the notice process sleeps
    between reads for 600 s at each login and shows nothing.
  - A user switches it off as D-062's notice: in the desktop's autostart settings, or with a file
    `~/.config/autostart/org.tgos.UpdateNotice.desktop` that says `Hidden=true`.
  - UNIT only. KDE Plasma's notification service and a real way back of greenboot with the note are **[UNTESTED]**.
- **Evidence:** E-222; `image/files/usr/libexec/tgos/tgos-failed-updates`, `src/tgos/dashboard/notice.py`,
  `tests/test_failed_updates.py`, `tests/test_login_notice.py`, [record](../evidence/fixes/update-notice/README.md).

### D-111

**`ujust tgos-updates status` says in words what updates do on this PC, and changes nothing**

- **Status:** accepted; UNIT.
- **Decided:** 2026-12-15 ([E-223](../DEVELOPMENT.md)).
- **Context:** `ujust tgos-updates` without a word follows the tested versions (D-085's recipe). On a held PC, or on one that
  follows the developer builds, that changes where updates come from. So a person who only wanted to know could not ask without
  changing something. `sudo bootc status` shows addresses and digests, not "held" or "developer builds"; it does not show the
  versions that updates skip (D-036), nor whether the daily update (Universal Blue's `uupd.timer`) is on.
- **Decision:**
  - The word `status` makes the recipe start `tgos-failed-updates status` at once, as the person, before it reads anything
    and without `pkexec`. No word still follows the tested versions.
  - The program only asks and reads: `rpm-ostree status --json`, `systemctl is-active` of the updaters, `systemctl show` of
    `uupd.timer` and `uupd.service`, `data/update-source.json` of the running image and the skip list. It writes nothing.
  - It names the running version and where updates come from, in words: the tested versions, a held version, the developer
    builds, one build held by its digest (with or without a tag), an address without TGOS's signature check, or an address
    that TGOS does not publish to. Then a version loaded for the next start, or another version that starts next. That one
    is told by its deployment, not by its number, because all developer builds carry one number; the same build under
    another address (as after `hold`) or with other kernel parameters is called the same build.
  - It says whether an update runs now, lists the skipped versions one per line with why and when, and says whether the
    daily update's timer is on now and after a restart (`systemctl disable` without `--now` changes only the second), or masked. It
    gives its next run, and its last run with the result.
  - Where it cannot tell, it says so instead of guessing: rpm-ostree does not answer (exit 1), systemctl does not answer,
    the list cannot be read as this user (it names the `sudo` command), or the list is damaged (then updates skip nothing).
  - Wording and the independent review: [record](../evidence/fixes/updates-status/README.md).
- **Rejected alternatives and why:**
  1. Bare `ujust tgos-updates` first shows the state and then asks: it would change what the guide and D-085's tests
     describe, and a PC in the middle of a bad update needs the plain command to keep working as it does.
  2. A part of `tgos status`: that command gives the platform's verdict, with exit codes that scripts read (CONTRIBUTING.md).
     Updates are another question.
  3. Reading the skip list through `pkexec`: a password prompt for a question that changes nothing. The output names the
     `sudo` command instead.
  4. Reusing `updating()`: it takes "cannot tell" for "an update runs", which is right before a change and wrong in a report
     (review M1).
- **Consequences:**
  - Times are systemd's own text in the PC's time zone. systemd keeps the last run of `uupd.service` only for this start:
    before the first run the output says "no run since the PC started" and points to the journal.
  - After a failed run `uupd.service` waits 60 s and tries again (`Restart=on-failure`). The daily-update line says so, but
    `systemctl is-active` calls that wait "activating", so in that minute the output also says that an update runs.
  - Addresses are judged by the running image's `data/update-source.json`.
  - UNIT only: real output of rpm-ostree and systemd on a PC is **[UNTESTED]**.
- **Evidence:** E-223; `image/files/usr/libexec/tgos/tgos-failed-updates`, `image/files/usr/share/ublue-os/just/60-custom.just`,
  `tests/test_failed_updates.py`, `tests/test_update_source.py`, [record](../evidence/fixes/updates-status/README.md).

### D-112

**TGOS starts greenboot's count of starts at the shutdown that writes an update into the boot menu, so that a first start that never reaches the health check is counted too**

- **Status:** accepted; UNIT; VIRTUAL (E-204, one lab VM run); PHYSICAL for the count alone (E-492, E-497), a way back was not seen on a PC. It amends [D-029](#d-029)'s consequence "a hang does not trigger the way back" and adds
  no health check of TGOS's own: the check is still greenboot's. *Later, 2026-12-16:* [D-135](#d-135) starts the same count at every
  shutdown with nothing loaded, for the running version's next starts (KI-151).
- **Decided:** 2026-12-15 ([E-224](../DEVELOPMENT.md)).
- **Context:** greenboot 0.16.4 to 0.16.7 sets `boot_counter` only after a failed health check, and GRUB's part of greenboot counts
  only with it. A new version whose first start never reaches the check (a kernel panic, a root file system that is not mounted, an
  emergency shell, a hang) therefore starts again at every restart ([KI-10](known-issues.md), E-177,
  [record](../evidence/fixes/boot-counting/README.md)). The daily update makes every version a first start on every PC.
- **Decision:**
  - A drop-in adds `ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm` to `greenboot-set-rollback-trigger.service`, after
    greenboot's own `ExecStop=` (which writes the trigger, the id of the update). At that shutdown `arm` writes `boot_counter`
    (greenboot's `GREENBOOT_MAX_BOOT_ATTEMPTS` plus one: four starts by default, as greenboot gives a version whose check fails),
    `boot_success=0` (on PCs with fact 2's glued line GRUB never writes it) and `tgos_counted=<the trigger's id>`.
  - It does so only when an update is loaded, greenboot's trigger names it, its finalization is not locked (D-086), greenboot is not
    counting failed starts of the running version itself, and greenboot's check passed in this very start (`record`'s note of this
    start, D-110). Anything unclear leaves GRUB's environment as it is. *Later, 2026-12-22:* or in an earlier start, while the count that
    began there goes on ([D-213](#d-213)).
  - `unfinalized` (D-089) clears the count together with the trigger when the update was not written into the boot menu, but only
    a count that `tgos_counted` names; greenboot's own count stays greenboot's.
  - When the count ends, GRUB starts the previous version and sets `boot_counter=-1`; greenboot sees its trigger's deployment not
    running, makes the previous version the default, and its check passes. `record` then lists the left version with
    `"why": "count"` (D-036's list, so updates skip it), but only when `tgos_counted` names it, and the login notice says that the
    update "did not finish starting, several times in a row" (kinds `count_ended`, `count_ended_unlisted`).
  - The build fails if greenboot's trigger unit loses the lines this relies on, or if another drop-in for it exists.
- **Rejected alternatives and why:**
  1. Leave KI-10 as it is, with the boot menu as the way out: a person who does not know the menu restarts into the same hang every
     time, and the daily update brings each version to every PC.
  2. Count only where `boot_success=1` at shutdown: on PCs with fact 2's glued `save_env` line it can be left from an older start
     (review F3). The note of this start is written only after a passing check.
  3. Count every update regardless of the check in this start: where greenboot's check never finishes (a masked health-check unit,
     a check that waits forever) the count would keep the PC on an old version for good, without a word (review F3).
  4. A count of exactly greenboot's setting: a version whose check fails would get three starts instead of four (review F2).
  5. Skip the count when the trigger names the running version (an update of kernel parameters only): it would protect nothing
     either way (below), and the plain rule is easier to test.
- **Consequences:**
  - A version that works but whose first four starts all end before greenboot's check passes (switched off at the login screen four
    times, power cuts) is left and skipped like a failed one until the next version. Every pass through GRUB counts, also the
    "UEFI Firmware Settings" entry and TGOS's key entry; Windows starts through the firmware and does not.
  - An update of kernel parameters only has the running version's id: when its count ends greenboot sees its own deployment, the
    old entry's check passes and clears the count, and the next start is the hanging entry again, without a count. Not worse than
    before.
  - A PC on which greenboot's check never passes gets no count, as before. A PC whose `grub.cfg` lacks greenboot's fragment never
    counts. The development PC has the fragment, with fact 2's glued line (E-205, PHYSICAL).
  - The way back after a failed check keeps its four starts. That the whole chain works at a real shutdown and start is
    **[UNTESTED]**: no VM has run it ([record](../evidence/fixes/count-starts/README.md), "Not shown"). *Later, 2026-12-15:* seen in a
    lab VM (E-204, VIRTUAL, [record](../evidence/fixes/count-starts/vm-e204/README.md)): `arm` ran after greenboot's `ExecStop=` within the 15 s stop timeout, four starts that
    stopped in the emergency shell were counted, and a failed check kept its four starts. Not on a PC.
  - *Later (E-500):* on a PC whose `/boot` is not a mount of its own, greenboot's unit up to 0.16.6 was not stopped at a shutdown at all, so there was neither a count nor a way back.
    greenboot 0.16.7, in the base of 0.1.10, stops its unit there too, and TGOS's count follows it (UNIT, each base's own systemd in namespaces). TGOS asks for a separate `/boot`.
- **Evidence:** E-224; `image/files/usr/libexec/tgos/tgos-failed-updates`,
  `image/files/usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf`, `image/build/build.sh`,
  `tests/test_unfinalized_trigger.py`, `tests/test_failed_updates.py`, [record](../evidence/fixes/count-starts/README.md),
  [review](../evidence/fixes/count-starts/review.md).

### D-113

**Where greenboot is installed, only greenboot's health check says that a start went well: Fedora's two-minute boot-success timer does not run**

- **Status:** accepted; UNIT; VIRTUAL (E-207, [record](../evidence/fixes/boot-success-timer/vm-e207/README.md)); not on a PC. It keeps [D-112](#d-112)'s rule that greenboot's check ends a count of starts.
- **Decided:** 2026-12-15 ([E-227](../DEVELOPMENT.md)).
- **Context:** Fedora's `grub-boot-success.timer` (grub2-tools, a user unit enabled for every user in TGOS's image, E-204) runs
  `grub2-set-bootflag boot_success` two minutes into any ordinary user's login, and that writes `boot_success=1` into GRUB's environment
  where `/boot` is writable. In TGOS's boot menu greenboot's `08_greenboot.cfg` is the variable's only reader (read in the sources,
  THEORETICAL; the lab's event logs show greenboot's two lines as its only writers, VIRTUAL): GRUB counts a start only after one that
  says 0. greenboot writes 1 itself after a passing check and 0 after a failed one. So the timer can only stop a count: a login before
  greenboot's verdict ends E-224's count of an update's first starts for one start, or for good on PCs with the glued `save_env` line
  ([KI-117](known-issues.md), [record](../evidence/fixes/boot-success-timer/README.md)).
- **Decision:**
  - A drop-in of the user unit, `/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf`, adds
    `ConditionPathExists=!/usr/libexec/greenboot/greenboot`. Where greenboot's program is installed, systemd skips Fedora's service.
    Without greenboot it runs as Fedora wrote it. (Later: from the version after 0.1.10 on it has no effect there either, because its program has no right to write, [D-268](#d-268).)
  - The build fails if greenboot's program is not executable there, if greenboot's health check is not enabled, if a file under
    `/usr/lib/systemd`, `/usr/local/lib/systemd` or `/etc/systemd` other than Fedora's unit names `grub2-set-bootflag` on a line that is
    not a comment, or if another drop-in for that unit is in the image.
- **Rejected alternatives and why:**
  1. Leave the timer, and write the gap down: a version whose check is stuck but whose desktop comes up would never be counted on
     PCs with the glued line, against D-112.
  2. Mask the timer (`systemctl --global mask`): the mask lives in `/etc`, which a PC merges with its own changes at each update, it
     says less to a person who looks at the unit, and it also switches the timer off where greenboot is not installed.
  3. A condition that asks systemd whether greenboot's check has finished: before the check starts its unit is `inactive`, the same
     as a unit that never runs, so the rule would need more states and more code for nothing that the plain rule loses.
- **Consequences:**
  - Nothing that TGOS's boot menu reads is lost where greenboot runs: a passing check writes 1. On a PC with a read-only `/boot`
    (`bootc install` mounts it so), where `grub2-set-bootflag` cannot write, the service ends as skipped instead of failed at a login while `boot_success` is 0 (a count, a failed check); where it is already 1 it also succeeded without writing before (E-207 run 1).
  - A start whose check is stuck while a desktop works is counted, like a hang; after four such starts the previous version starts
    (D-112). An older version whose check never passes after a count ended is no longer sent back to the left version by a login.
  - Owner-made state (THEORETICAL): if a person turns greenboot's check off after it passed in a start, and an update loads in that
    same start, the count runs out and the PC stays on the previous version, with no check to clean up. `arm` counts only after a
    check that passed in the same start, so a PC whose check is off gets no new count.
  - A drop-in that a person or an administrator adds later (`/etc`, `/run`, a home directory) can reset the condition: it is a default,
    not a lock. Helper scripts that a unit runs are not looked at by the build.
  - Seen in a lab VM (E-207, VIRTUAL, [record](../evidence/fixes/boot-success-timer/vm-e207/README.md)); **[UNTESTED]** on a PC and during an actual count.
- **Evidence:** E-227, E-207 ([lab run](../evidence/fixes/boot-success-timer/vm-e207/README.md)); `image/files/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf`, `image/build/build.sh`,
  `tests/test_boot_success_timer.py`, [record](../evidence/fixes/boot-success-timer/README.md),
  [review](../evidence/fixes/boot-success-timer/review.md).

### D-095

**What publishers say about Secure Boot, a TPM or attestation is recorded per title, with its source, and changes no status**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-107).
- **Context:** TGOS is built to give what anti-cheats ask of a PC's boot: Secure Boot, a TPM 2.0 and a measured boot that a verifier can
  check. For several titles the publisher or the anti-cheat's maker has said something about exactly that: Riot and EA said that Linux
  cannot prove the PC's state (`VAN-1`, `EA-2`), and Activision, EA, FACEIT, Riot, Ubisoft and the Delta Force team require Secure Boot or a
  TPM of Windows PCs. These statements were spread over blocker texts and the [requirements matrix](requirements-matrix.md); the game list
  could not say for which titles TGOS's own work is what a publisher names as missing.
- **Decision:** An optional field `trust_signals` in `data/games/games.yaml`: per statement its kind (`said_missing_on_linux`,
  `required_on_windows`, `required_on_linux`), the signals it is about (`secure_boot`, `tpm`, `attestation`), what was said (their words in
  quotation marks, our summary outside them), by whom, the statement's date, an http(s) source and, optionally, rows of the requirements
  matrix. `bench/gen_game_matrix.py` checks it (rows must exist in the requirements matrix; a Linux requirement needs a title with a
  Linux path) and lists it in its own section of the game matrix. Which signal a statement is about is our reading, and the matrix says so.
  Like a report (D-034), a statement never changes a status, a count or a blocker; a test checks that the matrix without the field differs
  only by that section and one sentence.
- **Rejected alternatives and why:** (1) A new status such as "blocked by platform trust": the status says whether a Linux path is open,
  and a statement does not open one; a second axis in the status would mix the two. (2) A separate file of statements: the statements
  belong to titles, and a separate file would repeat titles, ids and sources that can drift apart. (3) Only the "said missing on Linux"
  kind: the Windows requirements show where TGOS already has the same firmware features and only the vendor's Linux client or verifier is
  missing, which is the other half of the question. (4) Reading the signal from the text by a program: the statements use different
  words (EA names none of the three), so the reading is ours, written down and reviewed.
- **Consequences:** `tgos games` and the dashboard ignored the field at first; since [D-096](#d-096) they show it, still without changing
  advice, a status or the verdict. A statement is a dated quote: it must be read again when a list
  refresh touches its title, and a newer statement is added, not written over. The kinds do not say how hard a gap is to close; that is
  in [anti-cheat-trust-gap.md](anti-cheat-trust-gap.md).
- **Evidence:** `bench/tests/test_bench.py` (`test_trust_signals_are_shown_apart_and_change_nothing`, the `trust_signals` cases of
  `test_validation_rejects_bad_entries`), [record](../evidence/games-refresh-2026-12-15/README.md),
  [review](../evidence/games-refresh-2026-12-15/review-REPORT.md).

### D-096

**`tgos games` shows the publishers' statements and points to `tgos status`; the dashboard puts this PC's checks next to each, never green unless measured here on a physical PC**

- **Status:** accepted.
- **Decided:** 2026-12-15 (E-108).
- **Context:** Since [D-095](#d-095) the game list records, for 11 titles, what the publisher said about Secure Boot, a TPM or
  attestation. Only the generated matrix showed it. A player looks at `tgos games` and the dashboard's Games page, and the useful question
  there is the pair: what does the publisher ask for or say is missing, and what has TGOS shown about this PC for the same thing. The two
  tools differ: `tgos games` runs without root and reads no measurements ([D-045](#d-045)); the dashboard already shows `tgos status`'s
  checks and the last attestation.
- **Decision:** Both read the field through one parser, `tgos.games.trust_statements`, which drops a malformed statement, makes the text
  safe to print (no control characters, cut to a length) and accepts only an `http(s)://` source of printable ASCII. `tgos games` prints
  one line per statement under the game (the signals, the kind, who, when); `--details` adds the words, what the statement means for a TGOS
  PC and the source; below the games it says that the signals are the list's reading and that `ujust tgos-status` shows what this PC
  proves. The dashboard shows each statement and, next to it, the checks of `tgos status` for the same signals: SB-1 for Secure Boot, TPM-1
  for the TPM, MB-1 and MB-2 for attestation, and for attestation also the current result of the verifier configured for TGOS, named as
  not the publisher's. That row is green only if every check passes, VIRT-1 says the PC is physical, the status was measured on this machine as
  root (the root helper's snapshot or `pkexec tgos status`) and is current, and, for attestation, a current result says MET; otherwise it is at most WARNING (a virtual machine, an unknown platform,
  a status file or test data, a stale snapshot) or UNKNOWN (a check missing, no current attestation), and the text says which.
- **Rejected alternatives and why:** (1) Reading `/run/tgos/status.json` in `tgos games`: it would break D-045's promise that
  `tgos games` reads no measurements, and a file read without the dashboard's source and staleness checks could show an old or untrusted
  result as this PC's. A pointer to `ujust tgos-status` costs one line. (2) Folding a statement into the game's advice or status (for
  example "needs Windows" because a publisher requires a TPM there): a statement opens or closes no Linux path ([D-095](#d-095)); advice
  stays the status's. (3) One green or red mark per game for "the publisher's requirement is met": no publisher checks a TGOS PC, so a
  mark would claim the publisher's verdict. The row shows TGOS's own checks, labelled as such. (4) Counting MB-1 and MB-2 alone as
  attestation: they are this PC's own checks of its event log; nobody outside the PC has seen them until a verifier checks the boot.
- **Consequences:** The statements change no advice, status or verdict (tested for every real entry). The texts avoid "playable",
  "supported", "works on" and "compatible" (tested). The mapping of signals to checks (`TRUST_CHECKS` in `src/tgos/dashboard/model.py`)
  must follow the checks if their ids change. Only UNIT: the dashboard's window was not opened.
- **Evidence:** `tests/test_games_library.py` (`test_publisher_statements_are_read_as_the_list_holds_them_and_change_no_advice`,
  `test_a_malformed_statement_is_left_out`, `test_a_statement_from_another_list_cannot_reach_the_terminal_with_control_characters`,
  `test_this_pc_is_green_only_on_a_physical_pc_measured_by_the_root_helper` and others),
  [record](../evidence/games-trust-display/README.md), [review](../evidence/games-trust-display/review-REPORT.md).

### D-097

**The upstream proposals of roadmap task 8 are RFC kernel patches: a lockdown gate on switching IOMMU groups to identity, and an IMA record of the IOMMU state, after a fix for a crash that their tests found**

- **Status:** accepted (drafts; sending is a separate decision).
- **Decided:** 2026-12-15 (E-109).
- **Context:** Roadmap task 8 asks for two proposals: a lockdown gate for changing IOMMU domain types (threat-model R2) and a
  measured event that says the IOMMU is active (KI-30: run-time states are reported by the attester, not measured). TGOS
  closes R2 only in a running Protected Gaming Mode boot, by dropping `CAP_SYS_RAWIO` (D-015), and nothing measured says
  what the IOMMU does. A proposal in words is easy to ignore; a patch that builds and was tried is what kernel
  maintainers review.
- **Decision:** Three patches against v7.4-rc7, sent as one RFC series
  ([draft](upstream/iommu-lockdown-and-measurement.md)). (1) A fix: the type file's store checks the group's default
  domain again under the group's mutex, because the default domain is freed when the last device leaves the group, and a
  `DMA-FQ` write that raced with that removal oopsed unpatched v7.4-rc7 (3 of 3 stress runs). It has a `Fixes:` tag and
  goes first, so that it can be taken alone. (2) A lockdown reason `LOCKDOWN_UNRESTRICTED_DMA` in the integrity class,
  checked before `capable()` when a group is switched to `identity`. The generic name and the order follow the review of
  the 2021 VFIO no-IOMMU lockdown patch. (3) IMA critical data with the label `iommu`: one text line per PCI device with
  its group and default domain type, the configured default, the number of IOMMUs, and counts of devices without a group
  and of devices not known to be translated. It is taken at the end of the iommu core's initcalls (which wait for it),
  and again from a work item after each change to a group's type, each PCI device added to or removed from the bus or a
  group, and each IOMMU registered or unregistered. Each record has a sequence number, because IMA drops a record equal
  to an earlier one; a write that does not change the type adds no record. A short record with another event name
  stands in for one that does not fit or cannot be allocated. The patches carry no `Signed-off-by`: the kernel's rules
  let only a person certify the DCO, and sending them is a separate decision. Each changelog and the cover letter say that an AI
  assistant wrote them.
- **Rejected alternatives and why:** (1) Refusing every write to the type file under lockdown: `DMA` makes a group
  safer, and `DMA-FQ` is x86's default, so maintainers would have no reason to accept it. Whether `DMA-FQ` should be
  refused is asked in the cover letter instead. (2) Refusing `auto` too, as the first version did: the review showed
  that `auto` gives the type the group had at boot, which a remove and rescan of its device gives anyway, so refusing it
  protects nothing. (3) A reason named after the type file (for example `LOCKDOWN_IOMMU_DOMAIN`): VFIO's no-IOMMU mode is
  the same risk, and its review asked for a generic name. (4) Taking the record inside the type file's store, as the
  first version did: the walk over the groups can drop a group's last reference, which removes the group's sysfs files
  while one of them is being written; the review made it hang. (5) A measured event from user space (`TGOS-MB-4`,
  through `systemd-pcrextend` in the initrd): it says what a program read, once, and cannot see a change after boot. The
  kernel sees every change. (6) A firmware or boot-loader event: it cannot know what the kernel did with the IOMMU.
  (7) A record of only "IOMMU on or off": a verifier needs to know which devices are left untranslated (identity groups,
  devices with no group, VFIO's no-IOMMU mode), as the Intel platform opt-in can leave internal devices identity mapped
  (R6 F9). (8) Folding the fix into the lockdown patch: a bug fix that can go to the stable kernels should not wait for
  an RFC.
- **Consequences:** Nothing changes for TGOS until a kernel with the patches ships in Fedora and Bazzite. Then the type
  file would be locked by lockdown, which the measured command line proves, and not only by the unit that drops
  `CAP_SYS_RAWIO`. The drop stays needed: VFIO's no-IOMMU mode works under lockdown and needs only that capability (run L
  of E-109); patch 3 records it, patch 2 does not refuse it. The verifier could judge IO-1 and `TGOS-IO-3` from the
  record. The record does not follow domains that drivers attach (VFIO, iommufd), devices on other buses, or per-IOMMU
  settings; the cover letter says so. Sending waits for a decision, listed in [roadmap.md](roadmap.md#what-has-to-be-done-by-hand).
- **Evidence:** [record](../evidence/upstream-iommu-2026-12-15/README.md), [patches](upstream/patches/iommu-2026-12-15/).

### D-098

**The repository is under the Apache License 2.0, copyright "The TGOS Authors"; other people's files keep their own terms**

- **Status:** accepted.
- **Decided:** 2026-12-15, after a comparison of the options (an engineering reading of the licence texts, not
  legal advice).
- **Context:** The repository has been public since 2026-12-10 without a licence, so nobody could reuse its code, and the vendor
  briefs waited for one ([D-049](#d-049), KI-16). The comparison weighed four licences against what TGOS is: a derivative of Bazzite
  and Universal Blue, whose own repositories are under Apache-2.0, with an attestation agent and a verifier that an anti-cheat
  vendor might want to read, test or reuse in its own service.
- **Decision:** `LICENSE` holds the Apache License 2.0, word for word as the Apache Software Foundation publishes it (the same text
  as Bazzite's `LICENSE` apart from a leading blank line). The copyright line is "Copyright 2026 The TGOS Authors", in `NOTICE`:
  it names the people who wrote the repository's files and keeps personal names out of a public repository. `NOTICE` also lists the
  files that are other people's and keep their own terms: `data/tpm-roots/` (Microsoft's and AMD's certificates),
  `data/wellknown-keys/`, `tests/fixtures/secureboot-certs/`, `tests/fixtures/secureboot-dbx/` (BSD-2-Clause-Patent; the
  generated `src/tgos/status/dbxlist.py` comes from it), `tests/fixtures/shim/`, `evidence/fetched/`, and the kernel patches in
  `docs/upstream/patches/` with the kernel test change of [D-097](#d-097) (GPL-2.0-only, the kernel's licence, as every patch
  sent to the kernel must be).
- **Rejected alternatives and why:** (1) MPL-2.0: it keeps changes to TGOS's own files open, but a file-level copyleft is a new
  question for every vendor's lawyers, and TGOS asks vendors to read and reuse its verifier. (2) MIT: short, but without the explicit
  patent licence that Apache-2.0 gives, which matters for attestation code. (3) GPL-3.0: a vendor could not put TGOS's agent or
  verifier code into a closed client or service, and many companies' rules forbid it outright. (4) No licence, only public: nobody
  may reuse the code, which defeats the outreach.
- **Consequences:** The vendor briefs and the submission say "Apache-2.0". Files have no SPDX headers yet; the licence covers the
  repository through `LICENSE`. A BPF or kernel file, if TGOS ever ships one, needs a GPL-compatible licence of its own (R6-15).
  Not settled by this decision: the names and logos of Fedora and Bazzite in the image (KI-16 stays open for them); what the
  published images owe as source for the GPL software in them; whether text and code written with AI assistants carry copyright
  at all (the US Copyright Office's report of 2025-01-29 says purely AI-generated material does not), which affects how much of the
  repository the licence can grant, not whether it may be used.
- **Evidence:** [LICENSE](../LICENSE), [NOTICE](../NOTICE); the record of the choice of 2026-12-15 is outside the repository.

### D-100

**The installer ISO that the release run of 0.1.8 built and recorded is published on GitHub in parts, and GitHub's attestation signs that the joined parts are that file**

- **Status:** accepted, carried out step by step: the check and its workflow first, then the installation by hand (E-208), then
  the upload and the attestation (E-209). It changes [D-027](#d-027)'s "The installer ISO is not published". *Later:* all three
  done; the release `v0.1.8` has been public since 2026-12-16 00:57 UTC, and GitHub's attestation of the joined parts verifies
  ([record](../evidence/fixes/iso-publication/README.md#publication-e-209)).
- **Decided:** 2026-12-15, after the install work named the unpublished
  ISO as the first place where a newcomer gets stuck ([newcomer's reading](../evidence/fixes/first-boot/README.md), row 1).
- **Context:** without a published ISO a player cannot install TGOS ([D-063](#d-063)'s context). The release run of 0.1.8 built
  and recorded the interactive ISO `tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso` (6,214,385,664 bytes, SHA-256 `84d49995...`,
  [build record](../evidence/M4/0.1.8/iso/artifacts.txt), committed before the tag `v0.1.8`). The release run installed only the
  unattended lab ISO, built from the same image (E-144, [step 8 (a)](../evidence/M5/0.1.8/handoff-8a/README.md)); the interactive
  file itself was never installed (step 8 (b), [roadmap.md](roadmap.md) task 2). *Later, 2026-12-15:* installed by hand in lab VMs, on an empty
  disk and next to Windows' partitions (E-208, VIRTUAL, [record](../evidence/M5/0.1.8/iso-by-hand/README.md)). ISOs are not reproducible (KI-40), so a new build
  would not be the recorded file. GitHub takes no release file of 2 GiB or more
  ([GitHub's documentation](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)).
- **Decision:**
  1. The release `v0.1.8` on GitHub carries that file, cut by `split -n 3` into `tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part1` to `.part3`, and a file
     `SHA256SUMS` with the ISO's line and one line per part. The lab's unattended ISO, which erases a disk without asking, is
     never published.
  2. Before the upload, the file is installed by hand once in a lab VM, because the release run installed only the unattended
     variant (E-208).
  3. The workflow `.github/workflows/iso.yml`, started by hand on `main` after the release is public, downloads the parts as
     anybody would, joins them in order and computes the SHA-256 (`.github/scripts/iso-check.sh`). Only if it equals both
     `release/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.sha256` on `main` and the release run's record at the tag does GitHub's artifact attestation (Sigstore) sign
     "this name has this SHA-256". The job holds no secret and uses no key of the project; it runs only on `main`.
  4. The guide ([install-and-recovery.md](install-and-recovery.md) §2, step 1) says how to download, join (Windows `copy /b`,
     Linux and macOS `cat`) and check the file against the SHA-256 written in the guide itself, not against a file from the
     release page. `.github/workflows/guide-join.yml` runs those lines, as the guide gives them, on GitHub's Windows, Linux
     and macOS machines when a pull request into `main` changes the step (E-271). `gh attestation verify` checks the signature; it must name the workflow and `main` (`--signer-workflow`,
     `--source-ref`), because the predicate type is only a name that any workflow of the repository could use.
- **Rejected alternatives and why:**
  1. One file on another host (a download service, SourceForge, the project's own storage): each needs an account,
     which only the maintainer may create (CONTRIBUTING.md rule 6). It stays a follow-up: one file is easier for players than three.
  2. A new ISO built for the upload: it would not be the recorded file (KI-40).
  3. A small network installer that loads the image during the installation: not built and not tested.
  4. Signing the ISO with the update-signing key: that key signs only update images, in the job `sign` of `image.yml`, and is the
     maintainer's; a second use would widen what a stolen key could sign.
  5. Only the checksum: a person can check the file with it, but nothing shows that the parts on GitHub are the recorded file
     without trusting the page they came from; the attestation is made by GitHub's machine from the parts that GitHub serves.
- **Consequences:** once it is published, players can install TGOS without building it, but must join three parts (about
  12.5 GB of free space for a moment). The ISO is the release run's, with 0.1.8's known issues of the installer (KI-50, KI-51,
  KI-52 in [known-issues.md](known-issues.md)); no real PC has been installed from it. Each later version's ISO needs the same
  steps: installed by hand in a VM, uploaded in parts, then `iso.yml`. GitHub's immutable releases, a setting of the maintainer's,
  would keep the parts from being replaced after the check. The guide's join lines ran on GitHub's Windows Server, Ubuntu and
  macOS machines (E-271); no person has joined the parts on a Windows 10 or 11 PC or on a Mac yet.
- **Evidence:** `tests/test_iso_check.py` (25 tests; 24 fail without the script, [output](../evidence/fixes/iso-publication/old-code.txt);
  13 of 13 planted faults caught, [output](../evidence/fixes/iso-publication/mutants.txt)), an independent review
  ([review](../evidence/fixes/iso-publication/review.md)),
  [record of the publication](../evidence/fixes/iso-publication/README.md) (E-208, E-209).

### D-105

**A CA that carries DICE evidence issues EK certificates only with the EK purpose, or under Intel's own anchors**

- **Status:** accepted. It narrows [D-042](#d-042)'s accepted risk 1 (the residual of RE-1). UNIT.
- **Decided:** 2026-12-15 (E-210).
- **Context:** EKU chaining (D-042, RE-1) refuses a CA whose EKU names other purposes, but a CA with no EKU is not
  restricted (RFC 5280 4.2.1.12). So a DICE layer CA without an EKU still issued EK certificates. Its key belongs to the
  firmware layer it certifies, and whoever runs that layer can certify any key as an EK under a physical anchor. The
  danger of a fix: the per-device CAs of a DICE-based PTT are not stored and may carry TcbInfo. What the repository shows:
  no stored certificate carries a DICE extension; the development PC's Intel PTT chain ends at a key of Intel's On-Die CA
  ([D-066](#d-066)); the TCG DICE profiles give every DICE CA an EKU, which EKU chaining already judges.
- **Decision:** a CA in the path is a DICE layer CA if its certificate carries DICE evidence: an extension in TCG DICE's
  arc `2.23.133.5.4`, Open DICE's extension `1.3.6.1.4.1.11129.2.1.24`, or a key purpose in TCG DICE's arc (review RK-1).
  It may issue EK certificates only if its EKU names `tcg-kp-EKCertificate` (`2.23.133.8.1`), or if the chain ends at one
  of Intel's own anchors: the keys of Intel's On-Die CA (`INTEL_ON_DIE_ANCHOR_KEYS`) or Intel's DICE SubCA
  (`INTEL_DICE_ANCHOR_KEYS`), by the SHA-256 of the public key. There it is a warning, everywhere else a problem that
  names each such CA, its evidence and the anchor. Every CA of the path is judged; the EK certificate itself is not.
- **Rejected alternatives and why:**
  1. Refuse every CA with DICE evidence, also under Intel's anchors: a Nova Lake PTT whose CSME DICE layer CAs carry a
     non-critical TcbInfo without an EKU would get `not_met`. None is seen, but TGOS already trusts Intel's on-die PTT CA,
     which is CSME firmware too ([D-066](#d-066)), so refusing Intel's DICE layers would buy nothing.
  2. Exempt the DCP DICE Global Root as well: it certifies other licensees, whose firmware TGOS knows nothing about.
     D-042 already rejected moving the DICE anchor from the DCP root to Intel's SubCA; this decision keys only the
     exemption to the SubCA, so no trust file changes.
  3. Exempt only paths that pass through a stored Intel product CA (today the two `DICE_CSME_NVL_P_*` files), as the
     reviewer offered (RK-3): an Intel PTT of another generation or SKU would be refused until its product CA is stored,
     for a gain only against Intel's own products. The exemption covers every Intel product below the SubCA instead.
  4. Refuse every CA without an EKU: 142 stored intermediates and all 54 anchors have none; real chains would fail.
  5. Judge the DICE rule while choosing among candidate issuers: the anchor is not known then. As with D-066's rule it is
     judged at the end of the walk. A candidate with DICE evidence chosen ahead of a DICE-free twin can only fail closed.
- **Consequences:** no stored path changes (`test_control_ki62_no_stored_certificate_carries_a_dice_extension`). A
  genuine DICE TPM outside Intel's anchors whose EK issuer carries DICE evidence without the EK purpose is refused:
  `not_met`, never a false `met` (THEORETICAL; none seen). A layer CA that marks TcbInfo critical is refused by EK-5 under
  every anchor, Intel's included (RK-4); the exemption helps only non-critical DICE extensions. Below Intel's anchors
  every DICE layer CA is trusted as Intel's, and the security version in TcbInfo is not read (as D-066 does not read "SVN
  01"). **Still open (accepted, THEORETICAL):** a CA with neither an EKU nor DICE evidence looks like any EK issuing CA
  and issues; a DeviceID key holder can sign the next layer's CA certificate without evidence, and layers marked only by
  name or by DMTF SPDM OIDs are not detected.
- **Review:** an independent reviewer at `af9327a`: good, with small fixes (RK-1 to RK-6), all taken up; 29 of 29 planted
  faults are caught after the fixes.
- **Evidence:** [record](../evidence/fixes/ki62-dice-layer-ca/README.md), [review](../evidence/fixes/ki62-dice-layer-ca/review/REPORT.md);
  `tests/test_audit_ekcert.py`, section KI-62.

### D-106

**The verdict counts K-10 on TGOS protected boots: the kernel and the initrd of a published release (2026-12-15)**

- **Status:** accepted. It amends [D-009](#d-009) (a fifteenth counted check) and gives threat-model R10's planned
  remedy its first part.
- **Decided:** 2026-12-15 (E-211, roadmap task 6).
- **Context:** GRUB measures the kernel file and every initrd file into PCR 9 and shim measures the kernel's Authenticode
  digest into PCR 4, but nothing compared them: root could rebuild the initramfs, keep the measured line, and keep `met`
  (R10). TGOS boots its Bazzite base's kernel and initramfs unchanged (`image/build/build.sh` stops when the boot payload
  changes), so every image of a release has known files. The published images of 0.1.6 to 0.1.8 and the two bases of
  0.1.8 were read from the registry: their files' digests equal the PCR 4 and PCR 9 digests of the genuine lab boots of
  the 0.1.7 base and of 0.1.8 (VIRTUAL vectors), which shows that GRUB measures the raw file SHA-256.
- **Decision:**
  1. Each release publishes its kernel's Authenticode digest, its kernel file's SHA-256 and its initrd's SHA-256 per image
     variant in `data/reference/boot-files.json` (format `tgos-boot-files/1`, written by `tools/bootfiles.py` from the
     published images or the bases). The image build stops if the image's own files are not listed (section 8b).
  2. K-10 passes when the PCR 4 kernel of TGOS's path (shim, GRUB, kernel) is a listed kernel that no entry of any list
     withdraws; that entry's kernel file occurs exactly once among the PCR 9 extensions; directly after it come exactly
     the entry's initrd digests and nothing else; after the kernel's command line GRUB ran exactly one `initrd` command
     (PCR 8), whose arguments start like file names and are as many as the entry's initrd files (E-245 narrowed this
     from "GRUB's last `initrd` command names as many files", [KI-147](known-issues.md); [D-124](#d-124) adds that the
     files are on the kernel image's device, which is no network, `memdisk` or `proc` device, and that no PCR 8 command
     names `gfxterm` or `normal_exit`);
     and PCR 4, 8 and 9 are bound to the TPM. Only digests that replay binds are read: PCR 9's labels and event types are
     not. A missing or unreadable list fails (fail closed).
  3. K-10 counts in the verdict but is n/a unless the measured command line carries `tgos.mode=protected`, as PM-2.
  4. A remote verifier pinned to its own copy (a `boot-files.json` next to its shim allowlist) reads only that. The
     default copy on a booted ostree system also reads every installed deployment's list, so a rollback to an older
     release passes; a withdrawal in any list wins over the others.
  5. A non-empty `withdrawn` refuses the kernel of that entry in every list: the home of a deny-list for vulnerable
     kernels (BYOVK, threat-model §4.6). None is withdrawn yet.
- **Rejected alternatives and why:**
  1. Apply K-10 whenever the PCR 4 kernel is a listed one, whatever the marker (review RB-1, option b): TGOS's kernel is
     Bazzite's, so Bazzite PCs on the same base would be judged by TGOS's list and fail with any local initramfs, while a
     Fedora PC with one passes. That breaks D-009's rule that every distribution is judged by the same rules.
  2. A second, TGOS-only result beside Epic's verdict (RB-1, option c): useful for a relying party that wants "an
     unchanged TGOS release", but it needs a protocol change and a consumer; nobody asks for it yet. A relying party can
     require K-10 = pass and PM-1 = pass today.
  3. Read the labels of PCR 9 (file names): they are not covered by the digests, so they prove nothing.
  4. Allow further PCR 9 measurements after the initrd (for example an EFI stub's second measurement of the same
     initrd): none happens on TGOS's GRUB today (vectors), and every allowance is room for an overriding cpio. A base whose
     GRUB or kernel starts to measure more fails closed; the release run in the lab shows it.
  5. Keep the list only in the verifier: `tgos status` and the build gate need it too, and a list in the image is the
     release's own statement.
- **Consequences:**
  - A boot that drops `tgos.mode=protected` is judged like any distribution: an exchanged initrd then still gives `met`
    (R10 stays open for that case, review RB-1). *Closed by [D-330](#d-330) (E-640): such a boot is not `met` any more.* K-10 also does not read `ostree=`: any image built on a listed base
    boots the same files and passes K-10 (the deployment is not pinned; R10).
  - A PC with an initramfs built on it fails in Protected Gaming Mode: `rpm-ostree initramfs --enable`,
    `rpm-ostree initramfs-etc --track`, and a TPM disk unlock set up with `ujust setup-luks-tpm-unlock` (KI-135). This
    fails closed (`not_met`, never a false `met`).
    *(Corrected in E-547: the recipe has lines that would build one, but they never run here, [D-269](#d-269).)*
  - A verifier must know the PC's release: a verifier older than the release, and a release verifier judging a developer
    build on a newer base, give `not_met`. So a base change adds the base's entries first ([build-and-test.md, "Changing
    the base"](build-and-test.md#changing-the-base)), and a release publishes the list with its images.
  - Local status trusts root for the lists under `/ostree/deploy` (as for GRUB's allowlist, threat-model §4.4).
  - The NVIDIA image's entries were read from the registry only; no NVIDIA boot was measured. K-10 has never run on a
    physical boot. *Later:* it has once, and passed (E-282, PHYSICAL: `dev`'s agent and verifier judging the development PC's
    installed 0.1.8); a failing case on real hardware, an installed 0.1.9 and an NVIDIA boot are still open.
- **Review:** an independent reviewer at `85b48a2`: no forged log got past the rule; 13 findings (RB-1 to RB-13). Fixed:
  RB-2, RB-4 to RB-7, RB-11 to RB-13; recorded: RB-1 (this decision), RB-3 (§4.4), RB-8 (KI-135), RB-9 (consequences
  above), RB-10 (tests added; 23 of 25 planted faults caught, the other two cannot change a result).
- **Evidence:** [record](../evidence/fixes/boot-files/README.md), [review](../evidence/fixes/boot-files/review/REPORT.md);
  `tests/test_boot_files.py`.

### D-107

**A firmware log that does not replay in a PCR the policy never reads still fails MB-1, but no longer hides the other checks (2026-12-15)**

- **Status:** accepted; UNIT. It answers roadmap task 7 and the question [D-026](#d-026) left open, and narrows the
  cascade of [INV-06](security-invariants.md#inv-06).
- **Decided:** 2026-12-15 (E-213, review finding HW-1, risk R13).
- **Context:** MB-1 wants the log's replay to equal the TPM in PCR 0 to 9 and 14. When it does not, every other measured
  check became UNKNOWN, so an honest PC whose firmware leaves an event out of its log lost 12 counted checks and was told
  it looked like tampering (HW-1). The question was whether MB-1 may replay only the PCRs the policy reads and compare
  IMA's `boot_aggregate` with the TPM's own PCR 0 to 9. What the logs showed ([evidence](../evidence/fixes/firmware-log-gap/README.md)):
  1. The one public log of the known case (Exit Boot Services missing in PCR 5, go-attestation's
     `ebs_event_missing_eventlog`) is a SHA-1 log in the old TCG 1.2 format. TGOS refuses it anyway (no SHA-256, HW-2).
     Linux reads the firmware's final events table only for a crypto-agile log (`drivers/firmware/efi/libstub/tpm.c`),
     so on such firmware the Exit Boot Services events are always missing.
  2. Twelve public SHA-256 logs with published PCR values (go-eventlog: three named as a workstation, a laptop and a
     server host, nine cloud VMs) and the development PC's log (E-053, E-064) replay completely with TGOS's parser.
  3. Reports of PCR 0 alone differing on current PCs (fwupd issue 10745, an HP laptop, 2026; Launchpad 2047374, a
     Gigabyte board with Pluton, 2023) come without a log; their cause is undecided. A Boot Guard board fails PCR 7 (a PCR
     the policy reads) and a Framework laptop hands over an empty log: no rule short of ignoring those PCRs helps them.
  4. Canonical's secboot (TPM disk unlock in Ubuntu) checks the log per PCR and ignores a mismatch in a PCR its policy
     does not use (`efi/preinstall/check_tcglog.go`, mandatory PCRs).
  5. The policy now also reads PCR 2: the dbx check of option-ROM drivers (D-078). The set to bind is PCR 2, 4, 7, 8, 9
     and 14 (`measured.POLICY_PCRS`), not 4, 7, 8, 9 and 14.
- **Decision:**
  1. MB-1 stays strict: a log that does not replay every one of PCR 0 to 9 and 14 fails MB-1, so the verdict stays
     `not_met`. Epic's requirement 4 asks for a log that replays against the TPM (requirements-matrix EAC-4), and nobody
     knows whether Epic's service accepts less.
  2. When every PCR the policy reads replays and IMA's `boot_aggregate` equals the TPM's own PCR 0 to 9 (read locally,
     or bound by the verified quote), the other checks keep their own results (`checks.gap_excused`). MB-1 names the PCRs
     that do not replay and calls a firmware that leaves events out the most likely cause, not a proven one.
  3. MB-2 and K-1 read three facts from every PCR: a measurement-error separator, a second separator, an event whose
     data contradicts its digest. A gap can hide them (independent review RG-1), so with a gap those two checks can fail
     but not pass (`checks.GAP_UNPROVABLE`).
  4. The remote verifier tries the quote a second time with the attester's values for exactly the PCRs the policy does
     not read; the PCRs it reads always come from the replay and PCR 10 from the IMA list. It accepts the gap only if no
     PCR the policy reads differs.
  5. The seal of a log with a gap is compared with the TPM's own PCR 0 to 9 (`ima.check_boot_aggregate(tpm_pcrs=...)`);
     the signed result keeps the replay's hash in `replayed_pcr0_9` and adds the TPM's in `tpm_pcr0_9`.
- **Rejected alternatives and why:**
  1. Let MB-1 pass or warn on such a gap: that would claim Epic's requirement 4 is met for a log that does not replay,
     with no word from Epic and no real SHA-256 log of such a PC.
  2. Keep the full cascade (D-026 as it was): the counted checks that read only bound PCRs then say nothing on an honest
     PC, and MB-2 called the firmware's fault a change after boot.
  3. Excuse only the known Exit Boot Services pattern in PCR 5: on Linux that pattern belongs to SHA-1 logs, which TGOS
     refuses anyway, and it would not help the PCR 0 reports.
- **Consequences:**
  - Such a PC is still `not_met`, now with one failing check and two unverified (MB-2, K-1) instead of twelve unverified.
  - A remote quote that differs from the replay only in a PCR the policy does not read now verifies: TPM-1 and
    `quote.ok` pass when root extends such a PCR after boot (before, TPM-1 failed). The seal then does not hold, so nothing
    is excused (review RG-6).
  - Remotely the log is the attester's: MB-1 says that who left the events out cannot be shown.
  - Every gap tested is made by removing events from the genuine lab boot (UNIT). No PC with a SHA-256 log that does not
    replay has been seen; a log from one is still wanted (KI-18).
- **Review:** an independent reviewer: one medium (RG-1, MB-2 and K-1 could pass across a gap) and five lows. Fixed: RG-1,
  RG-2 (wording), RG-3 (tests that never reached the second try), RG-4 (seal fields); RG-5 is this record; RG-6 is
  recorded above and tested. 20 of 22 planted faults caught; the other two cannot change a result.
- **Evidence:** [record](../evidence/fixes/firmware-log-gap/README.md), [review](../evidence/fixes/firmware-log-gap/review/REPORT.md);
  `tests/test_firmware_log_gap.py`.

### D-108

**The development verifier keeps at most 1 GiB of evidence and results and rotates its audit log: the oldest records go first (2026-12-15)**

- **Status:** accepted; UNIT. It closes the threat-model row "fill the verifier's disk"
  ([threat-model.md](threat-model.md) section 4.5) for the development verifier; [KI-31](known-issues.md) stays open.
- **Decided:** 2026-12-15 (E-217).
- **Context:** the verifier keeps every appraised evidence body (up to 32 MiB as sent) and every signed result in
  `<state>/results/` (verifier-11), and writes a line to `<state>/audit.jsonl` for every session, appraisal and refused
  request. Nothing bounded either. Any client can get sessions and appraisals with a software TPM and its own CA (the
  result says `untrusted`), and one client address stored 1.6 GiB in 30 s
  ([measurement](../evidence/fixes/round4b/protocol/psess_appraisal_load.txt)). Refused requests need no TPM at all. A
  full disk stops the verifier for every attester and can disturb the rest of the machine.
- **Decision:**
  1. `<state>/results/` has a size limit, 1 GiB by default (`tgos verifier --store-limit MiB`, `STORE_LIMIT`). To make
     room the verifier removes the oldest files first (by modification time), also files from before a restart: it
     counts the directory when it starts. A file it cannot remove stays counted and the next oldest goes; if no room can
     be made, the new file is not written.
  2. An evidence body larger than the whole limit is not kept, and nothing is removed for it. The appraisal still runs and
     returns its signed result. The audit record of each appraisal says whether its evidence and its result are still
     kept (`evidence_stored`, `result_stored`).
  3. `audit.jsonl` is renamed to `audit.jsonl.1` before a line would take it past 64 MiB (`AUDIT_LIMIT`; `.1` becomes
     `.2`, and so on), and three old files are kept (`AUDIT_KEEP`). Every audit field is cut to 300 characters and ten list
     items, so one line has a few KiB at most.
  4. So the state directory holds at most about 1 GiB + 4 × 64 MiB, plus its two key files, whatever clients send, as
     long as the verifier is the only one that writes there. `GET /v1/verifier` names the limits.
- **Rejected alternatives and why:**
  1. Refuse new appraisals when the store is full: then one client that fills it stops every other attester, which is
     the denial of service this record is about.
  2. Keep no evidence of an `untrusted` attester (one whose EK certificate chains to no configured anchor): it narrows
     who can fill the store, but the store would still have no bound for an attester with a real TPM, and evidence of
     refused attesters is what an operator looks at first.
  3. A limit per client address: clients behind one address share it, and many addresses together still fill the disk.
     A public verifier needs a proxy with its own limits in any case (KI-31).
  4. Leave it to the operator (a file system or quota of its own, the advice before): the limit costs little in the
     verifier, and the development verifier is often run without that care.
- **Consequences:**
  - A client that sends enough pushes older evidence, results and audit lines out. The relying party gets its signed
    result in the HTTP response, so nothing it relies on is lost; an operator who must keep records copies them elsewhere
    first.
  - A full disk is still possible from outside the verifier (other programs, files added to the state directory while it
    runs). A write that fails then answers `500` and the session is already used up, as before (review RD-6).
  - The disk bound adds no limit on CPU or memory; those are the limits of [attestation-protocol.md](attestation-protocol.md#21-limits).
- **Review:** an independent reviewer: five lows (RD-1 audit fields not cut, RD-2 the audit said evidence was kept after its
  own result pushed it out, RD-3 a file that cannot be removed, RD-4 a bad `--store-limit` gave a traceback, RD-5 a result
  larger than the limit was not recorded) and RD-6 (recorded above, not changed). All five fixed and tested; 23 of 23
  planted faults caught.
- **Evidence:** [record](../evidence/fixes/verifier-disk/README.md), [review](../evidence/fixes/verifier-disk/review/REPORT.md);
  `tests/test_verifier_disk.py`.

### D-114

**The installer ISO gets Fedora's graphics firmware through bootc-image-builder's own definitions, copied byte for byte with three packages added (a fourth since E-272), and its build stops when the firmware is not in the ISO**

- **Status:** accepted; UNIT. The lab's first ISO build with it and a VM run of that ISO are pending; that the firmware also reaches
  the installer's initrd is THEORETICAL until then, and the effect on a real PC is **[UNTESTED]**. *Later, 2026-12-16:* the lab's build
  passed the check with the firmware in both the initrd and install.img (a lab build fact), and an unattended install worked in a VM
  (VIRTUAL, [record](../evidence/fixes/installer-firmware/lab/README.md)); a real PC is still **[UNTESTED]**.
- **Decided:** 2026-12-16 ([E-270](../DEVELOPMENT.md)).
- **Context:** the installer has the graphics drivers but none of their firmware (KI-06, E-229). The pinned bootc-image-builder
  (image-builder 89.0.0) takes the installer's packages from its built-in Fedora image type `bootc-rpm-installer`, which lists
  `linux-firmware` and Wi-Fi firmware but not `amd-gpu-firmware`, `intel-gpu-firmware` or `nvidia-gpu-firmware`; Fedora's own
  installer platform in the same file lists all three. This version has no setting that adds packages to the installer, but it has
  a switch that reads all of its definitions from a folder instead of its own copies (`IMAGE_BUILDER_EXPERIMENTAL=yamldir=`,
  `pkg/distro/defs/loader.go`; [sources](../evidence/fixes/installer-firmware/sources/)).
- **Decision:**
  - `image/installer/bib-defs/` holds image-builder v89.0.0's own definition files: the four of the root, `fedora/imagetypes.yaml`
    and `bootc-generic/imagetypes.yaml`. Each was found byte for byte in the pinned binary. The only change is three marked lines that
    add the three packages to `bootc-rpm-installer`. `UPSTREAM.sha256` holds each file's SHA-256 without those lines and the pinned
    image's digest; a unit test fails when a file or the digest in `lab/image-iso.sh` differs.
  - `lab/image-iso.sh` gives the folder to the ISO builds only (the interactive ISO, the lab's unattended ISO and `--stock`; the
    lab's disk image is built as before) with `--log-level info`, so that image-builder prints that it read the folder. A build stops,
    and its ISO is renamed `*.FAILED-firmware-check`, when that line is missing or when `tools/installer-firmware-check.py` does not
    find AMD, Intel and discrete NVIDIA firmware in both the initrd and install.img and the three packages in install.img's rpm
    database. The evidence of each build gets the check's output and the SHA-256 of the definitions it used.
  - All three packages, as in Fedora's own installer, not only AMD's: the installer is the first thing a person sees, on any card.
- **Rejected alternatives and why:**
  1. Leave it, a message only (KI-06 so far): the installer's pages worked on a Radeon RX 9070 XT on the firmware's simple screen
     (E-062, 0.1.7), but at the firmware's resolution, with the error message, and nobody has tried other cards.
  2. Add the firmware afterwards: unpack install.img, add the files from Fedora's RPMs, pack it again, and put a second archive
     behind the initrd, in `lab/iso-interactive-finish.sh`. It works without image-builder's switch, but it is TGOS's own surgery on
     a 1 GB squashfs and on the initrd that the boot loader loads, with its own download, signature check and compression, where
     the switch lets image-builder, dracut and the existing RPM signature check do it the usual way.
  3. Another image type of image-builder (`bootc-installer`, `bootc-generic-iso`), where a container that TGOS builds is the
     installer's system: the way upstream recommends for new work, but a new installer pipeline whose every step (MOK page, clock,
     kickstart, E-208's install by hand) would need doing and testing again before 0.1.9.
  4. Wait for upstream: the fix belongs in `bootc-rpm-installer` of image-builder itself, and nothing is filed yet; a later pin with
     it would let this folder go.
- **Consequences:**
  - The ISO and the initrd get larger. The three RPMs are 30, 14 and 99 MB, and their files are already compressed; expected: about
    140 MB more in install.img and about as much in the initrd (127 MB in 0.1.8), which is loaded into memory at the start. Measured
    sizes come with the first build. The ISO may need a fourth release part (three parts of 2 GiB leave 228 MB over 0.1.8's size);
    `.github/scripts/iso-check.sh` takes any number of parts. *Measured (2026-12-16, the lab's build at dev 750f390):* the ISO is
    6,685,982,720 bytes (+7.6 %), so the next release needs four parts and the guide's join step must name four; initrd.img
    269,867,276 (+113 %), install.img 1,372,766,208 (+328 MB, about twice the estimate, not explained); the build's installer kernel
    and Fedora updates differ from 0.1.8's too.
  - Amended 2026-12-16 (E-272, KI-118): a fourth line adds `mt7xxx-firmware` the same way, MediaTek's Wi-Fi firmware, which
    Fedora's own installer platform also has. Its RPM is 32 MB of already compressed files, so about 33 MB more in install.img.
    The check asks for it in install.img only: 0.1.8's initrd has no driver of those PCIe cards, only the SDIO `mt7921s`, so
    they load in install.img (E-272); the check's report names the Wi-Fi drivers of both files.
  - The folder is tied to one version of bootc-image-builder. A new pin needs the new version's files with the three lines again
    (`image/installer/bib-defs/README.md`), or the folder's removal if that version lists the packages itself. The switch is
    experimental in image-builder; if a later version ignores it, the build stops at the missing log line or the firmware check.
  - The firmware comes from Fedora 45's repositories like the rest of the installer and is checked against Fedora's key by the
    existing step of `lab/image-iso.sh`.
- **Review:** an independent reviewer: "not ready", 3 medium (records missing and one statement not marked THEORETICAL; the
  evidence left out the code that bootc-image-builder runs for an ISO, `bib_legacy.go`; nothing tied the folder to the pinned
  digest) and 8 low; all answered in E-270.
- **Evidence:** [record](../evidence/fixes/installer-firmware/README.md); `tests/test_installer_firmware.py`.

### D-115

**Pin the deployment on protected boots with TGOS's own initramfs: fs-verity required, and the composefs digest measured into PCR 11 (2026-12-15)**

- **Status:** accepted 2026-12-16 and built (0.1.9) (E-258, UNIT). The prototype ran in a lab VM (E-231,
  VIRTUAL, [records](../evidence/pinning/E-231/README.md)): a protected start of the pinned image mounts composefs with `verity=require`, and PCR 11 holds exactly
  `enter-initrd`, `tgos-deployment:composefs-verity:cfs-sha256:<digest of the booted .ostree.cfs>`, `leave-initrd`,
  `sysinit`, `ready`; a changed copy of an object file, without fs-verity, gives read errors; an older `.ostree.cfs` put
  in place of the booted one stops the start; a PC with a layered package keeps working. A fresh `bootc install-to-filesystem`
  of the image (never started) and an updated VM had byte-identical `.ostree.cfs` files (the note's question 2, E-231
  step 6, VIRTUAL, [records](../evidence/pinning/E-231/README.md), `118ec57`). For the built change (`c4ebea4`), an install
  from TGOS's ISO, which deploys through Anaconda, gave the same `.ostree.cfs` as an update, without fs-verity until
  `tgos-verity-migrate` ran on its first start (E-231 steps 8b and 9, VIRTUAL, one run each). In both cases the ostree
  commits differed in metadata: so K-11 keys on the `.ostree.cfs`
  digest, one per image. Not shown: a physical PC, GitHub's runners building the same initramfs. K-11 stays
  shown and not counted ([D-121](#d-121)), and `pins_deployment` stays false until a lab run of a release build.
- **Decided:** 2026-12-15 (E-230), to find a way around the upstream gaps of R10.
- **Context:** K-10 pins the kernel and the initrd on TGOS protected boots ([D-106](#d-106)), but not what the initrd
  mounts. The 0.1.8 initrd mounts composefs without fs-verity, and the command line cannot switch verity on
  ([note](../research/deployment-pinning.md), [evidence](../evidence/pinning/README.md)).
- **Decision (proposed):** option B of the note.
  1. TGOS builds its own initramfs: Bazzite's dracut configuration and one TGOS module.
  2. The image's `prepare-root.conf` asks for verity, so ostree writes every file's digest into the composefs image when
     it deploys. The initrd keeps Bazzite's `enabled = yes`. On `tgos.mode=protected` boots only, the module writes
     `/etc/ostree/prepare-root.conf` with `enabled = verity`.
  3. A unit computes the composefs image's fs-verity digest from its content. It measures
     `tgos-deployment:composefs-verity:sha256:<digest>` into PCR 11 with `systemd-pcrextend`. It runs between
     `enter-initrd` and `leave-initrd`, under `measured-os`, with `FailureAction=reboot-force`. Verity mode does not
     check the image file itself, so this measurement is what pins it.
  4. The initrd's emergency units cap PCR 11 before the shell starts.
  5. The protected entry gets `systemd.tpm2_measured_os=1`. K-6 counts `ostree.prepare-root.composefs=`, `composefs=`
     and `composefs.digest=` there. (Not as built: measured-OS mode stays off; see "As built" below.)
  6. A verifier check, K-11, requires exactly `enter-initrd`, the TGOS event and `leave-initrd` in PCR 11. It compares
     the digest with a published list. It is shown and not counted until it has run on a real PC.
- **Rejected alternatives and why:**
  1. Signed composefs with a per-build key: the config applies to every boot of the deployment. A PC with layered
     packages would not boot at all, and the derived images would need a new, signing release pipeline.
  2. bootc's composefs-native backend with a UKI: it needs a fresh install, has no layering and is still experimental, and
     a signed UKI was rejected ([D-019](#d-019)).
  3. IMA `ima_policy=tcb`: it hashes game files on first use, and its log grows with every file and carries home-directory
     paths.
  4. Measuring from the real root (after the switch): the code that measured would be part of what it measures.
- **As built (E-258), after the lab run:**
  - The initramfs comes from the base's dracut procedure plus `tgos-pin` (`image/build/build-initramfs.sh`). It was the
    same in every lab build of one commit (three desktop, two NVIDIA builds); dracut's log stays out of the image, which
    otherwise differed in the name of dracut's temporary folder.
  - dracut logs a file it cannot install and goes on. So the build reads the new initramfs back and stops when part of
    `tgos-pin` is missing or changed, or when another unit, drop-in or setting would undo it (E-268, UNIT;
    `src/tgos/policy/initramfs.py`; the published dev build `g866747a` passes, 0.1.8 fails).
  - **systemd's measured-OS mode stays off** (release review, B1). With `systemd.tpm2_measured_os=1`,
    systemd v262 also starts `systemd-tpm2-setup-early` and `systemd-tpm2-setup`. They make an SRK (0x81000001) and an EK
    (0x81010001) persistent in the TPM when none is there, and allocate NV indexes for NvPCRs. That happens on a TPM that
    Windows shares, which [CONTRIBUTING.md](../CONTRIBUTING.md) rule 5 forbids. The units ran on E-231's protected starts (VIRTUAL,
    software TPM; whether that TPM gained handles is the lab's step 8). The mode would also start `systemd-pcrproduct`
    (an NvPCR), and `systemd-pcrosseparator` (PCRs 0-7, 9 and 12-14) if an initrd carried it. Instead, TGOS's drop-ins
    give `systemd-pcrphase-initrd`, `systemd-pcrphase-sysinit` and `systemd-pcrphase` the condition
    `ConditionKernelCommandLine=tgos.mode=protected` in place of `ConditionSecurity=measured-os`. They and
    `tgos-measure-deployment` get `SYSTEMD_FORCE_MEASURE=1`, which `efi_measured_os()` reads first (systemd v262
    `src/shared/efi-loader.c`). PID 1 evaluates every other unit's `ConditionSecurity=measured-os` without it, so no
    other unit measures or provisions anything, now or in a later systemd. K-11 asks for the whole word
    `tgos.mode=protected` in systemd's own reading of the line, not for the measured-OS word. UNIT (unit files read,
    drop-in rules from `systemd.unit(5)`); the lab's step 8b runs it.
  - fs-verity is required only once the deployment's `.ostree.cfs` has it (`tgos-pin-config`), and, since [D-214](#d-214), only when
    `tgos-verity-migrate` has marked the deployment: the image's own fs-verity did not show that its files had it (KI-254). It reads the file's
    `FS_VERITY_FL` with `lsattr` (e2fsprogs, in the base); the base has no `fsverity` program, and the build fetches
    nothing (review B2: the first image checks of PR 167 failed at `dnf install fsverity-utils` without network).
    Requiring it on files without it stopped the start at `/sbin/init` (E-231 A). Until then the word says `composefs`
    and K-11 shows the deployment as not pinned.
  - *Changed for 0.9 ([D-320](#d-320)):* the setting is `no`, nothing but this program switches fs-verity on, and `post-copy` is not run any more. What follows is how 0.1.9 and 0.1.10 do it.
  - `tgos-verity-migrate.service` switches fs-verity on where it is missing. Its timer starts it two minutes into every
    start, after greenboot's check, `tuned` and `boot-complete.target` (E-263). It runs `ostree config set
    ex-integrity.fsverity maybe`, then switches fs-verity on for each object itself, without ostree's sysroot lock, and then
    runs `ostree admin post-copy` (any object still without it, then each `.ostree.cfs`). Without that setting new objects
    get no fs-verity, so the unit sets it again if it went missing. `ostree config` remounts the read-only `/sysroot`
    writable in a mount namespace of its own, as `ostree admin` does (ostree 2026.4 `ot-main.c`; E-231 B5), and the
    object walk does the same. The walk makes ostree's own request (`_ostree_fsverity_enable`: version 1, SHA-256,
    4096-byte blocks, no salt), because the composefs image's digests were computed with those values; it follows no link,
    and skips an object that a prune removes meanwhile or that is open for writing. When post-copy did all of it (245,935
    objects in 7.6 minutes and 7.5 % more disk in the VM, E-231 B), it held the sysroot lock for minutes during the
    start: greenboot's check and `tuned` timed out on `bootc` calls that waited for it, and the first start after the
    update ended degraded (E-231 step 8b on `c4ebea4`, VIRTUAL, [records](../evidence/pinning/E-231/README.md)). Step 10 showed the
    lock: post-copy held an OFD write lock on `/sysroot/ostree/lock`; `ostree config` calls also waited in the kernel, in a
    remount and behind btrfs's write-back throttling, not on the lock. Post-copy now holds the lock only for what the walk left and for the
    composefs images. In lab VMs on `e921e7f` (E-231 step 11, VIRTUAL, one update and one ISO install;
    [records](../evidence/pinning/E-231/step11/README.md)) it held the lock about 4 to 5 s, after a walk of 97.6 s and 69.1 s,
    and the first start was left alone: logins at 13 to 14 s, the system `running` before the timer fired, no `bootc` call
    timed out. A power-profile switch made during post-copy waited for it (4.9 s). During the install's walk one switch took
    18.6 s while `mount` processes waited in a remount's `sync_filesystem` for the walk's write-back (Dirty up to 445 MB;
    that they were `bootc`'s is likely, not shown). If the namespace or the remount fails, post-copy does all of it, as before.
    A PC that is always shut down within 2 minutes of starting never migrates, and its protected starts stay unpinned; a
    shutdown during the walk or post-copy stops them, and the next start goes on from what the filesystem had written. On the old build
    (post-copy only, E-231 step 10, VIRTUAL, one run each) a clean reboot 10 s into the migration stopped the unit in 5 ms;
    a hard reset 35 s in kept none of its work (no object had fs-verity afterwards), and in both cases the next start came
    up unpinned and migrated again.
    Nothing runs at a start whose greenboot check failed: greenboot rolls back or restarts inside its check (greenboot
    0.16.7), and a failed check that leaves the PC running waits for the PC's owner (review RE263-3). If post-copy ends without giving
    the image fs-verity, the unit writes the deployment down and leaves it until the next deployment (review RP-3); a filesystem
    without fs-verity (ext4 without its feature, xfs) answers so at once, and nothing runs. In a lab VM the first run took
    2 minutes and 27.8 s of CPU, with a memory peak of 2.4 GB as the unit's cgroup counts it, page cache included (E-231
    step 8b). It runs at `Nice=19` with idle I/O priority and `MemoryHigh=512M`: above 512 MB the kernel reclaims the
    unit's own memory, page cache included (review RE263-7; the effect on a running game is not measured; its peak was
    512.6 MB in step 11). The idle I/O priority has no effect under the `none` I/O scheduler, which the lab VM's disk
    uses (step 11); NVMe disks commonly use it too (not checked on a PC). So since E-269 the walk syncs its own
    filesystem (`syncfs`) whenever it has dirtied 64 MiB (since [D-238](#d-238): 8 to 64 MiB, with a rest after each sync, and in the order of the inodes), when the system's Dirty reaches 128 MiB (at most once a second,
    or once in four times as long as the last sync took), and once at its end, before post-copy. In a btrfs stand-in
    without fs-verity (extended attributes in place of Merkle trees; UNIT, [record](../evidence/fixes/verity-pacing/README.md))
    the peak Dirty fell from 692-727 MiB to 106-126 MiB and a remount during the walk from 0.38-0.48 s to 0.11-0.24 s, for
    about 30 % more writes to the disk. A sync commits the whole filesystem, other programs' dirty data too (on Bazzite
    `/var` shares it, a Steam download for example): each commit is smaller, but there are more of them, so other writers
    meet more short commit waits during the walk (not measured). The 18.6 s wait was not reproduced there. In a lab VM (VIRTUAL, one run, [records](../evidence/fixes/verity-pacing/vm/README.md))
    the six power-profile switch calls during the paced walk took 0.68 to 2.07 s, and the peak Dirty was 68 MB. E-231's one slow switch without pacing (run B1, another build) took 18.6 s, but its run A1 had 1.0 s, so whether the pacing made the difference is not shown: one run each. The cost: the walk took 130.8 s against 69.1 s, 68.6 s of it (52 %) in its 68 syncs, about 1.9 times as long. That is an estimate: the comparison is with E-231 five days earlier, and no run without the change was made the same night. Not on a PC.
  - The measurement and the shells' cap use `--graceful` only where the firmware has no TPM 2.0 (no ACPI TPM2 table). Where
    it has one, a failed measurement restarts the PC (`FailureAction=reboot-force`) and a failed cap keeps the shell from
    starting, so PCR 11 cannot stay zero for root to extend the whole sequence (review RV40-1). UNIT, in a sandbox: E-231 C
    tried a VM without a TPM and a masked unit, not a failed extension with a TPM present **[UNTESTED]**. The cap is strict
    wherever the command line names `tgos.mode=protected` once quotes and backslashes are taken out, a superset of the
    lines on which systemd's reading has the word and the barriers run (reviews RP-2, B1; RB1-1, E-260). On other starts
    a shell's cap now extends PCR 11 too where a TPM 2.0 answers, because the script sets `SYSTEMD_FORCE_MEASURE=1`
    (RB1-2); it touches nothing persistent in the TPM. systemd reads `$SYSTEMD_PROC_CMDLINE` in place of `/proc/cmdline`
    (v262 `proc-cmdline.c`), and the kernel puts a dotless `KEY=VALUE` word into init's environment, so such a word would
    change the line the barriers' condition reads. K-6 refuses every `SYSTEMD_*` word on the protected entry, and K-11
    needs K-6 (tests in `tests/test_deployment_pin.py`, E-260).
  - The image's own copy of `boot-files.json` gets the build's initramfs as `image build VERSION`, only for a kernel the
    list holds for the image. A release adds its initramfs under its version from a lab build before the release run
    ([build-and-test.md](build-and-test.md#publishing-a-version)); `tools/bootfiles.py --registry` reads TGOS's own layers
    for that (E-257). INV-17 names the initramfs as the one boot file TGOS changes.
  - `CrashAction=reboot` in the initrd, since E-262 (`99tgos-pin/tgos-crash-reboot.conf`, installed as
    `/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf` in the initramfs only; it also says `CrashShell=no`, systemd's
    default, because the crash shell would be `/bin/sh` from PID 1 without the emergency units' PCR 11 cap). When `/sbin/init` cannot run after
    the switch (an exchanged composefs image, a file whose fs-verity was taken away; E-231 A), the initrd's systemd
    restarts the PC instead of freezing. A failed exec of the system's init returns to systemd's `main()`, which calls
    `freeze_or_exit_or_reboot()` with the initrd's crash action (systemd v262 `src/core/main.c`, `crash-handler.c`).
    It was first not taken: in E-231 C it made GRUB start the same protected entry again and again (7 rounds in 181 s),
    because nothing counted the starts. Since [D-135](#d-135) every start is counted, so after four such starts GRUB
    starts the previous version. A TPM that fails every extension restarts the PC the same way (`FailureAction=reboot-force`).
    systemd waits 10 s, so its message can be read, and restarts without `sync()`; the initrd has written only to `/run`,
    and GRUB keeps its count itself. The setting covers every crash of the initrd's PID 1, and General starts too, which use
    the same initramfs: a General start that fails there now restarts every 10 s instead of freezing, and it is counted
    like the others. Not covered: a missing `/sbin/init` (`ENOENT`), where systemd starts `/bin/sh` from the system as
    PID 1 instead (`do_reexecute`); nothing crashes, and in a lab VM such a start waited at the shell's prompt (VIRTUAL,
    [KI-152](known-issues.md)). Since E-262's review (RC-2) `tgos-measure-deployment` measures such a start as
    `unpinned:init`, because it opens the system's init before it measures a pinned word, and since E-372 it then fails,
    so its `FailureAction=reboot-force` restarts a protected start before the switch, and the start is counted (VIRTUAL, four restarts
    in a lab VM, then the previous version, [records](../evidence/fixes/init-restart/vm/README.md)). A General
    start keeps the shell: nothing is measured there, and when both versions share the broken file it is the last way
    in (ostree versions share every object whose content is the same, and 0.1.8 and `cb3eb86` shared systemd's). Then
    the previous version's protected start restarts too, or, before E-372, ends at the shell. Nor a
    system's own systemd that fails after the switch: it reads the system's configuration, not the initrd's. Nor an init
    whose library is missing: the new PID 1 ends and the kernel panics; since [D-130](#d-130) that panic restarts the PC
    after 30 s.
    These still loop, as D-135 says: the first start after an
    install (nothing counted it yet), a PC whose greenboot check never passes, a fault that the previous version shares
    (a TPM that refuses every extension, objects without fs-verity that both versions use), and two deployments of one
    image on the bootc path (an update of kernel parameters). GRUB shows its menu at each restart, so a person can choose
    General; an unattended PC loops ([KI-151](known-issues.md)). UNIT; the lab repeats E-231 C with counting
    **[UNTESTED]**.
  - Not taken: `rd.shell=0` or `rd.emergency=reboot`. The cap makes every value extended from an initrd shell one that K-11
    refuses, and the initrd's shell without a password is the base's on every entry.
- **Consequences:**
  - D-106's build rule "the boot payload is unchanged" becomes "the kernel is unchanged and the initrd is this build's".
  - PCs need fs-verity switched on for their existing ostree objects before a protected boot can use verity.
  - A fresh install of a D-115 image needs a filesystem with fs-verity. bootc 1.17.1 calls `ensure_verity` whenever
    the image's `prepare-root.conf` says `enabled = verity` (`crates/lib/src/install.rs`, `ostree_prepareroot.rs`). That
    gives every object fs-verity and sets `ex-integrity.fsverity` to `true`, so `bootc install` (and the disk images
    built with it) fails on xfs, or on ext4 without its `verity` feature. This was read in source for the release,
    not run. btrfs, Bazzite's default, has fs-verity. Updates are not affected (E-231 B3), and whether the installer
    ISO's path goes through it is not known **[UNTESTED]**.
  - K-10 still accepts the base's initramfs, which measures nothing, for a listed kernel; K-11 shows such a boot as not
    pinned. Only counting K-11 closes that.
  - `/etc`, `/var` and runtime root stay open (R10).
  - Whether a PC with layered packages may use Protected Gaming Mode is still to be decided.
- **Review:** an independent reviewer read the note against the sources and the 0.1.8 initrd. It confirmed the facts about
  the command line, the config order and the password-less shell. It found 14 points (PF-1 to PF-14), all folded into
  the note:
  - verity mode does not check the composefs image itself;
  - the emergency path runs `emergency.service`, and isolating it measures `leave-initrd` before the shell;
  - `rd.shell=0` in the initrd is overridden by the command line;
  - `composefs=` starts bootc's root setup;
  - turning on fs-verity later does not rewrite old images.
- **Evidence:** [note](../research/deployment-pinning.md), [evidence](../evidence/pinning/README.md),
  [review](../evidence/pinning/review/REPORT.md).

### D-116

**Do not take systemd's signed TPM reports as attestation input now (2026-12-16)**

- **Status:** accepted. THEORETICAL: read from systemd's v262 source and manual pages, not run (E-233).
- **Context:** systemd 262 signs a "system report" with the TPM (`systemd-report --sign=`). The survey of related
  projects asked whether TGOS should accept it before extending its own evidence format
  ([note](../research/systemd-signed-reports.md)).
- **Decision:** the verifier does not accept such a report, as evidence on its own or next to TGOS's quote. Look again
  when the base ships systemd 263 or later.
- **Why:**
  1. systemd 262 has no nonce option (`--nonce=` came in 263), and the quote's qualifying data is empty, so a report can
     be replayed ([INV-07](security-invariants.md#inv-07)).
  2. The quoted PCR set is fixed and leaves out PCR 6, PCR 8 (GRUB's command lines, which K-6 reads) and PCR 10 (the
     IMA seal).
  3. The signing key's tie to the EK is an optional voucher of no fixed format, not credential activation.
  4. If the TPM has no persistent EK, the first signature makes one persistent. On the development PC that breaks rule 5
     of [CONTRIBUTING.md](../CONTRIBUTING.md), so `--sign=tpm2` is never run there.
- **Rejected alternatives:**
  1. Accept the report as is: it would give up freshness and the key binding that every check rests on.
  2. Build TGOS's evidence on systemd's format now: the format is marked experimental and has no verifier.
- **Consequences:** TGOS keeps its own quote and evidence format. A later step could add systemd's NvPCR certification
  next to TGOS's quote: TGOS's credential activation as the voucher, and TGOS's nonce through `--nonce`. That step first
  needs a lab VM case.
- **Evidence:** [note](../research/systemd-signed-reports.md), E-233.

### D-117

**A platform key that is a known test key (PKfail) makes SB-1 a WARN, not a FAIL (2026-12-16)**

- **Status:** accepted. UNIT: synthetic logs made from the test vectors (`tests/test_pk_test_key.py`). No real PC with a
  test platform key was measured (E-235).
- **Context:** Some boards left the factory with a platform key (PK) that the firmware maker's sample code shipped as a
  test key, and the private key of one of them is public (Binarly's "PKfail", 2024, [BRLY-2024-005](https://binarly.io/advisories/brly-2024-005),
  [CERT VU#455367](https://kb.cert.org/vuls/id/455367)). Whoever holds a PK's private key can
  sign new KEK, db and dbx contents. fwupd's HSI report flags such a PK (attribute `org.fwupd.hsi.Uefi.Pk`), and TGOS did
  not look at the PK's contents at all: SB-1 only asked whether the PK is set ([note](../research/fwupd-hsi.md), E-234).
- **Decision:** `interpret()` in `src/tgos/policy/measured.py` reads the PK's contents from its PCR 7 configuration event
  (the event's data is bound to its digest) with fwupd's rule: a certificate whose subject or issuer contains
  `DO NOT TRUST` or `DO NOT SHIP`, or AMI's test key by the SHA-1 of the entry. TGOS also matches the words in any case of
  their ASCII letters, and in the bytes of an entry that is not a readable certificate. SB-1 is then a WARN that names
  the entry, with the remediation to install the board maker's firmware update. The name is shown without control
  characters, and an unreadable entry's bytes are not shown. A PK that cannot be read (not a signature list, more than 16
  entries) leaves SB-1 as it was and says that the test was not made. Only the first PK configuration event before the
  PCR 7 separator is read; a later one is an anomaly, as before.
- **Why a WARN:**
  1. A WARN keeps `met` (`SATISFIED` in `checks.py`). A FAIL would refuse every player whose board maker shipped a test
     key, for a fault the player cannot fix without a firmware update.
  2. The key matters only when someone uses it, and the uses that change what boots show in other checks (reasoned from
     the code, not tried against a real attack). A db certificate enrolled with it that verifies a boot component is a
     PCR 7 authority that is not well known, so SB-2 and K-1 fail. A program dropped from dbx with it fails K-1 if it is
     on Microsoft's list, whatever this PC's dbx holds ([D-078](#d-078)). Deleting the PK puts the firmware in Setup
     Mode, and `SecureBoot` is then measured as 0, so SB-1 fails.
  3. Epic's requirement is "Secure Boot enabled", which a test PK does not change.
- **Rejected alternatives:**
  1. A FAIL: see 1. It would add no protection that SB-2, K-1 and D-078 do not give on the boot being judged.
  2. Leave it out: the player and the vendor would not learn that the board's Secure Boot keys can be replaced by anyone
     with administrator rights on any system on the PC.
  3. A list of every leaked test key: TGOS found none beyond fwupd's rule. A leaked production key is not detectable
     this way, and neither is a test key whose name is spelled otherwise (`DO-NOT-TRUST`) or a UTF-16 name inside an
     entry that is not a readable certificate.
- **Consequences:** `tgos status`, the dashboard's Secure Boot tile and the verifier's result show the finding. The
  runtime-only SB-1 (no measured log) does not read the PK. The SHA-1 path was tested with another certificate's hash
  put on the list, not with AMI's key itself, which TGOS does not have.
- **Evidence:** E-235, [tests/test_pk_test_key.py](../tests/test_pk_test_key.py),
  [record](../evidence/fixes/pk-test-key/README.md).

### D-118

**The verifier refuses a TPM key with ROCA's fingerprint (2026-12-16)**

- **Status:** accepted. UNIT: a simulated TPM with real RSA keys of ROCA's form, through the real verifier
  (`tests/test_ek_roca_verifier.py`). No real Infineon TPM with such a key was read (E-236).
- **Context:** Infineon's RSA library made keys whose private key can be computed from the public key (ROCA,
  CVE-2017-15361; Nemec et al., ACM CCS 2017). A remote verdict rests on two TPM keys. Credential activation shows that
  the answer came from whoever holds the EK's private key, and the AK's signature over the quote shows that it came from
  whoever holds the AK's. If either private key can be computed, software without the TPM can answer, and the verdict
  says nothing about the PC. `tgos status` warned about such an EK certificate since D-048, which proposed the refusal for
  the EK checks; the verifier accepted the key, and a simulated TPM with a ROCA-form EK got `met_on_virtual_tpm`.
- **Decision:**
  - `src/tgos/tpm/structures.py` holds the fingerprint test (the moduli test of the authors' detector, 38 primes) once,
    for the verifier and for `tgos status`.
  - An RSA EK whose modulus has the fingerprint is a problem of the EK certificate check: the TPM is `untrusted`, TPM-1
    fails, and the verdict is `not_met`. The TPM's own EK public area is tested, since credential activation encrypts to it.
  - An RSA AK whose modulus has the fingerprint fails `check_attestation_key`: the verifier refuses the session.
  - A verifier that allows a missing EK certificate (development use) still names the weak EK.
  - Every maker's key is tested. A modulus from another generator has the fingerprint by chance with a probability of
    about one in 240 million.
- **Why:**
  1. The EK and the AK are the proof that a TPM took part. A WARN would let `met` rest on a key that can be computed.
  2. The key decides, not the maker's name in the certificate: a key with the fingerprint is weak whoever made it, and
     the names are not needed to test it.
  3. ECC keys are not affected and are not tested.
- **Rejected alternatives:**
  1. A warning, as `tgos status` gives: see 1.
  2. Testing only certificates that name Infineon: see 2.
  3. Refusing by Infineon's firmware version: no primary list could be read (D-048), and a firmware update need not
     change a key that already exists.
- **Consequences:** a PC whose TPM has such an EK or makes such AKs never gets `met` (UNIT: shown with a simulated
  TPM, not with a real Infineon TPM). An honest TPM whose key has the fingerprint by chance (about one in 240 million
  keys) is refused too. Whether Infineon's firmware update
  replaces the factory EK and its certificate was not checked. The authors estimated the work to compute a 2048-bit key
  at 140.8 CPU years, $20,000 to $40,000 on rented machines in 2017
  ([authors' page](https://crocs.fi.muni.cz/public/papers/rsa_ccs17)), which a cheat seller could pay once per TPM. The local check (`tgos status`) still only
  warns, because it attests nothing to anyone.
- **Evidence:** E-236, [tests/test_ek_roca_verifier.py](../tests/test_ek_roca_verifier.py),
  [record](../evidence/fixes/ek-roca/README.md).

### D-119

**The verifier refuses a TPM certificate that its issuer revoked, from a stored revocation list (2026-12-16)**

- **Status:** accepted. UNIT: throw-away keys through the real chain walk (`tests/test_tpm_revocation.py`). The stored list
  was made from the makers' CRLs fetched on 2026-12-16 (E-237). No real EK certificate under a revoked CA was seen.
- **Context:** until now the verifier checked no revocation. The stated defence against a CA whose key leaked was to take
  that CA out of `data/tpm-roots` (D-043, D-044, threat model 4.2). That does not stop a TPM that sends a copy of the CA
  in its own chain: the anchor above it still issues it, and the path is accepted. The makers publish CRLs at the
  addresses their certificates name. 122 could be fetched (95 distinct and readable with every `cryptography` release). Their 182 entries revoke 3 stored
  issuing CAs (Nationz's first certificates of its CAs 001 to 003, re-issued under the same keys) and 179 certificates
  that are not stored (178 under Microsoft's TPM root, 1 under Infineon's ECC root). The 85 CRLs of issuing CAs revoke no
  EK certificate.
- **Decision:**
  - `data/tpm-roots/revoked.json` (format `tgos-tpm-revocations/1`) holds each revoked certificate as its serial number,
    its issuer's key and, where a stored CA of the CRL's issuer name holds that key, that name. `tools/tpm_roots.py
    add-crl` writes it. It reads a CRL only if a stored CA's key verifies the CRL's signature. It refuses delta,
    indirect and reason-partitioned CRLs, unknown critical extensions, a CRL dated after its fetch, an older CRL from the
    same address, an issuer key that is neither RSA nor EC, and an empty list where RFC 5280 asks for at least one
    element (NSING's and Nations Technologies' CRLs: `cryptography` 51 refuses them, 50 reads them).
  - The verifier reads the list of the trust set that covers the directories it is given, without a flag, and says at
    start whether it has one. A certificate counts as revoked when an entry has its serial number, the entry's key
    verifies its signature, and the entry's name (if it has one) is the certificate's issuer, as DER or as text.
  - The EK certificate, every candidate issuer (stored, sent by the TPM, or a pinned non-strict one), and every strict
    anchor are checked. A revoked candidate is an issuer with a problem, so a renewed copy under the same key is used
    instead. A revoked anchor is not used.
  - A list that exists but cannot be read refuses every EK certificate.
- **Why:**
  1. Revocation is the makers' own statement that a certificate must not be trusted. Taking a CA out of the trust set
     cannot express it for a CA that the TPM sends.
  2. A stored snapshot is the same choice as the dbx list (D-078): the verifier makes no network request, depends on no
     maker's server being up, and tells no server which TPM maker a player has.
  3. The key and the serial number decide, and the name only narrows. A name can be encoded otherwise in the CRL than
     in the certificates (AMD's per-product CRLs leave out the `OU=IT` that the CA certificates carry). AMD also keeps
     CAs of two names under one key, each with its own serial numbers, so an entry must not hit the sibling when the
     name is known (review RV37-1). Where no stored CA has the CRL's name, the key alone decides, which fails closed.
- **Rejected alternatives:**
  1. Fetching CRLs or asking OCSP at each attestation: a network dependency and a privacy leak, and when the server
     does not answer, the verifier would have to fail open or refuse every TPM of that maker.
  2. Matching by the issuer's name and serial number alone, as RFC 5280 does: the name is not always encoded alike, and
     an entry could hit a certificate that another key issued.
  3. Leaving it as before, with "take the CA out": see Context.
- **Consequences:**
  - Today the list changes no real path. Nationz's three revoked CAs have renewed copies under the same keys in the
    trust set, and no other stored certificate is revoked.
  - The list is a snapshot. Several makers' CRLs were past their next update when fetched (Nationz 2023, NSING and
    Nations 2024). A revocation made after the fetch counts only after `add-crl` is run again.
  - Coverage has gaps ([KI-145](known-issues.md)): the CRL address of AMD's 38 fTPM issuing CAs answers HTTP 400, and
    the CRLs of NSING and Nations Technologies are refused (an empty issuer alternative name). Intel's On-Die CA CRL is
    not strict DER (NULL parameters after its ECDSA algorithm, the On-Die root's own defect); since E-239 `add-crl`
    reads such a CRL when that is its one defect, both its algorithm fields name the same ECDSA algorithm, and its
    signature verifies over its original bytes. It has no entries (CRL number 2 of 2019-08-14).
  - The list is not pinned in `index.json`. Deleting it switches revocation off, and the verifier then says so at start.
- **Evidence:** E-237, [tests/test_tpm_revocation.py](../tests/test_tpm_revocation.py),
  [record](../evidence/fixes/tpm-revocation/README.md),
  [fetched CRLs](../evidence/fetched/tpm-crls-2026-12-16/README.md).

### D-120

**The verifier accepts only RSA attestation keys, because of TPM-Fail (2026-12-16)**

- **Status:** accepted. UNIT: a simulated TPM with an ECDSA AK through the real verifier (`tests/test_ak_ecc_refused.py`).
  No real TPM with an elliptic-curve AK was used.
- **Context:** TPM-Fail (Moghimi, Sunar, Eisenbarth, Heninger, USENIX Security 2020, <https://tpm.fail/>): the ECDSA and
  ECSchnorr signing of Intel's firmware TPM (CVE-2019-11090) and of an STMicroelectronics TPM chip (ST33, CVE-2019-16863)
  takes a time that depends on the secret nonce. The authors recovered the private key from signature timings; for
  Intel's fTPM a local program took 4 to 20 minutes, as they report. Until now the verifier accepted an ECC AK with a
  fixed ECDSA scheme. A cheat on such a TPM could make an ECDSA AK, let the verifier bind it to the EK by credential
  activation (the TPM really made it), recover its private key from timings, and then sign quotes of any PCR values: a
  `met` for a boot that never happened. Fixed firmware exists, but TGOS has no source that maps the firmware version a
  TPM reports to the fix (D-048 (6), KI-71), and that version is the TPM's own statement. TGOS's agent has always made
  RSA AKs (`tpm2_createak -G rsa -s rsassa`, `src/tgos/agent/agent.py`), and every stored vector's AK is RSA.
- **Decision:** `check_attestation_key` refuses every AK that is not RSA, and the fixed signing scheme must be RSASSA or
  RSAPSS. The verifier refuses the session (`create_session`), and `verify_quote` refuses the quote, with a reason that
  names TPM-Fail and D-120.
- **Why:** nothing TGOS makes changes, and the one way a timing attack on an AK turns into false evidence is closed for
  every TPM, fixed or not, without a firmware list.
- **Rejected alternatives:**
  1. Refusing ECC AKs only on Intel and ST TPMs (by the EK certificate's maker): other makers' ECC signing was not
     shown safe, and a list of makers would need upkeep for no gain, since TGOS makes RSA AKs.
  2. Refusing by firmware version: no source maps it to the fix (see Context).
  3. Refusing ECC EKs too: an EK only decrypts (credential activation with an ECC EK is ECDH, not a signature), and
     TPM-Fail is about signing. Not changed; an ECC EK stays accepted. (Later refused for another reason: one TPM, one
     identity, [D-123](#d-123).)
- **Consequences:** a third-party agent that makes an ECC AK gets an error at session start, as for the other AK refusals.
  The ECDSA branch of `quote.verify_signature` stays but is no longer reached by `verify_quote`.
- **Evidence:** E-238, [tests/test_ak_ecc_refused.py](../tests/test_ak_ecc_refused.py),
  [record](../evidence/fixes/ak-ecc/README.md).

### D-121

**K-11: the deployment in PCR 11 is shown, not counted (2026-12-16)**

- **Status:** accepted. UNIT: systemd's log records built as systemd 262 writes them, and a simulated TPM through the real
  verifier (`tests/test_deployment_pin.py`, E-240). No real PC and no lab VM has booted an initrd that measures a
  deployment, so K-11 has never passed on a boot.
- **Context:** [D-115](#d-115) (proposed) has TGOS's own initrd measure the deployment it mounted into PCR 11, between
  systemd's `enter-initrd` and `leave-initrd`; its prototype measures `tgos-deployment:composefs-verity:cfs-sha256:<hex>`,
  the SHA-256 of the deployment's `.ostree.cfs` (D-115's text still says `sha256:`; the image has no `fsverity` program).
  Nothing read that measurement yet. systemd writes a record of each value it extends to
  `/run/log/systemd/tpm2-measure.log`; PCR 15's records there name the machine ID and the file systems.
- **Decision:**
  1. The agent and `tgos status` read that log after the quote (or after reading the PCRs) and keep only PCR 11's
     records, each as its SHA-256 digest and its word. The evidence carries them as `pcr11_log`.
  2. The verifier takes PCR 11 only from a verified quote whose selection covers it.
  3. K-11 replays the records against PCR 11 (the shortest prefix that reproduces it counts). Each counted record must be
     the SHA-256 of its word, and the words must be exactly `enter-initrd`, one TGOS word, `leave-initrd`, then `sysinit`
     and `ready` or a prefix of them. The word must say `composefs-verity`, and its digest must be in
     `data/reference/deployments.json` (0.1.9 is the first release in it, E-491; the release steps add a release's digest with
     `tools/deployments.py`, E-259) and not withdrawn in any list.
  4. The order proves something only if the initrd measured from the start of the boot; otherwise PCR 11 is zero when
     root gets control, and root can extend the whole sequence itself. So K-11 also needs: K-10 matched an initrd whose
     `boot-files.json` entry has `pins_deployment: true`, set by hand only after a lab run showed that this initrd
     measures the deployment and stops a protected boot when it cannot (the prototype still measures with `--graceful`:
     the real D-115 change must not on protected boots), and, since [D-129](#d-129), that it drops `CAP_SYS_RAWIO`
     before the measurement and measures `unpinned:rawio-holder` when a process keeps it, and, since
     [KI-152](known-issues.md) (E-262), that it measures `unpinned:init` when the system's init does not open; K-6 passes (no `SYSTEMD_FORCE_MEASURE=0`, no masked pcrphase
     unit); and `systemd.tpm2_measured_os` is on in every reading of the measured line. Changed by E-258 (D-115,
     review B1): measured-OS mode stays off, and K-11 asks instead for the whole word `tgos.mode=protected` in
     systemd's own reading, the condition under which TGOS's units measure.
  5. K-11 is not in `VERDICT_CHECKS`. It is n/a off TGOS protected boots. Locally, a digest that no list names is
     `unknown`, not a failure: a release cannot list its own deployment, because the list is one of the files the digest
     covers. The dashboard shows K-11 among the informational checks.
- **Why:** the reading side can be built and tested now, without the image change, and it fails closed: until a release
  ships D-115's initrd and the lab marks it, K-11 fails on every protected boot and changes no verdict.
- **Rejected alternatives:**
  1. Counting K-11 now: it has not run on a real PC, and every protected boot of every release would be `not_met`.
  2. Sending the whole log: PCR 15's records name the machine and its disks.
  3. Computing the expected PCR 11 from the list alone, without the log: it works for a pass, but a failure could not say
     why.
  4. Trusting a K-10 pass alone (first version, review RV40-1): K-10 checks digests, not that the initrd measures.
- **Consequences:** every protected boot shows K-11 failing until D-115 ships. Counting it needs a decision after a run on
  a real PC. The words of the emergency cap (`tgos-emergency`) come from the prototype and are [UNTESTED]. systemd also
  reads credentials from SMBIOS type 11 OEM strings, which the command line does not show ([KI-146](known-issues.md)).
  The word is the initrd's own report: nothing after the boot checks that the running root is still that deployment.
- **Evidence:** E-240, [tests/test_deployment_pin.py](../tests/test_deployment_pin.py),
  [record](../evidence/fixes/deployment-pin/README.md).

### D-122

**The protected entry imports no system credentials (2026-12-16)**

- **Status:** accepted. UNIT: systemd's source read ([systemd-source.txt](../evidence/fixes/import-credentials/systemd-source.txt))
  and measured lines judged by the real evaluation (`tests/test_import_credentials.py`, E-241). No VM and no real PC had booted
  with the word yet. *Later:* VIRTUAL (E-242, [record](../evidence/fixes/import-credentials/vm-e242/README.md)): a protected boot with the word ignored an SMBIOS credential
  that carried a unit, the General entry imported it; not on a PC.
- **Context:** systemd imports system credentials from the SMBIOS type 11 OEM strings on every PC, from qemu's fw_cfg, from
  the kernel command line and from the initrd, in the initrd and again after it. The credentials `systemd.extra-unit.*` and
  `systemd.unit-dropin.*` add units and drop-ins. Firmware writes the OEM strings, the measured command line does not show
  them, and K-6 reads only the command line ([KI-146](known-issues.md), found by the review of E-240). No TGOS file uses a
  system credential (the review searched `image/`, `data/`, `packaging/`, `src/` and `lab/`); the base image's own units were
  not listed.
- **Decision:**
  1. `data/protected-kargs.conf` gains `systemd.import_credentials=no`. In systemd v262.1, `import_credentials()` reads it
     before any import and returns. The General entry drops it with the other protected words and imports as before.
  2. Installed PCs get it with the update: bootc applies the kargs.d change, `tgos-update-kargs` does the same on the
     rpm-ostree path, and the installer reads kargs.d.
  3. K-6 counts, on a protected line, every `systemd.import_credentials` word in any spelling (`-` or `_`, the `rd.` form)
     whose value is not one of systemd's false values: a bare word, `yes`, an empty value and a value systemd cannot read all
     leave the import on. Which of several words systemd takes is not modelled (fail closed).
  4. K-6 does not count the word's absence yet. It will once the lab case E-242 has shown that a protected boot with the word
     ignores an SMBIOS credential, and a release with the word has been out for one release cycle (0.1.10 at the earliest),
     so that an updated PC does not fail K-6 for a word its update has not added yet.
- **Why:** the word removes the whole path at its source, in the initrd and after it, without guessing which credential
  could do harm. A K-6 rule for the absence alone would fail every installed PC today.
- **Rejected alternatives:**
  1. Counting the absence now: every 0.1.8 PC would fail K-6 before its update could add the word.
  2. Showing the absence as a K-6 warning now: every 0.1.8 PC would warn about something only its update can fix, and the
     update fixes it anyway; KI-146 says so instead.
  3. `systemd.import_credentials_filter=`: newer than v262.1 (not in 0.1.8's list of keys), and a filter must name every
     harmful credential.
  4. Reading the OEM strings in the agent and judging them: they are not measured by GRUB, so root could hide them.
- **Consequences:** a protected boot no longer takes credentials from firmware, a VM's host or the initrd. Anything that
  would need a system credential on a protected boot must ship as a file in the image. In a VM with vsock,
  `systemd-ssh-generator` still adds `sshd-vsock.socket` without a credential (review RV41-1); such a boot is never `met`.
  Fedora's patches to systemd 262.1 were not read.
- **Evidence:** E-241, [tests/test_import_credentials.py](../tests/test_import_credentials.py),
  [record](../evidence/fixes/import-credentials/README.md).

### D-123

**One TPM, one identity: the verifier takes only the RSA 2048 EK of template L-1 (2026-12-16)**

- **Status:** accepted. UNIT: the real verifier with simulated TPM keys (`tests/test_tpm_identity.py`, E-246); every EK the
  lab recorded (the eight genuine VIRTUAL vectors in `tests/vectors/`, made by swtpm) is that key. No EK public area of a
  real TPM is recorded. On real hardware (PHYSICAL, E-280): `check_endorsement_key` accepted the development PC's Intel
  PTT RSA endorsement key, made as TGOS's agent makes it, as template L-1
  ([fields](../evidence/physical/first-start-0.1.8-2026-12-16/raw/tpm-ek-template.txt)). A whole session of the `dev`
  verifier with that TPM has not run (its `met` in E-280 came from 0.1.8's verifier, which predates D-123). *Later:* a whole
  `dev` verifier session (d9236014) accepted the PC's L-1 EK in `create_session`, with the quote's qualifiedSigner matched and
  enforced, and gave `met`, `hardware_trust: physical` (E-282, PHYSICAL, one session); the refusal of another template on real
  hardware is **[UNTESTED]**.
- **Amended (E-251, fourth audit A4-3):** the L-1 rule checks the public area that the client sends. Only the quote's
  qualifiedSigner, which holds the AK's Qualified Name under the EK, ties those bytes to a key in the TPM. The H-1 key
  has L-1's name algorithm and symmetric key, so the TPM activates a credential made for an L-1-shaped area that carries
  H-1's modulus. With the qualifiedSigner check (`enforce`, the default of `tgos verifier`) such a quote fails; in
  `report` mode (the `Verifier` class's default, for harnesses) it gave `met` and a second pseudonym. So "one TPM, one
  pseudonym" below holds where the check is enforced. Since E-251 the result says `subject.ek_pseudonym_bound`, false
  when the quote did not tie the pseudonym's EK to the AK, and `tgos verify-result` names a false one.
- **Context:** `subject.ek_pseudonym` is how a relying party bans or rate-limits a TPM ([D-041](#d-041)), and the protocol
  said that one TPM has one. But a TPM carries one endorsement key per TCG template its maker certified, and the verifier
  took RSA and ECC EKs alike. The development PC's Intel PTT holds three certified EKs, RSA 2048, ECC P-256 and ECC P-384
  ([chain](../evidence/physical/intel-ptt-ek-chain.md), PHYSICAL), so its owner could present three unrelated pseudonyms, each
  `met` with physical trust (third audit, A-1, [KI-148](known-issues.md)). TGOS's agent always recreates the RSA EK of the
  TCG EK Credential Profile's template L-1 (`tpm2_createek -G rsa`) and reads its certificate at NV index 0x01C00002, or asks
  the maker's service, which issues certificates for that key.
- **Decision:** `create_session` refuses every EK whose public area is not template L-1, compared field by field: RSA 2048,
  nameAlg SHA-256, objectAttributes 0x000300B2, authPolicy PolicySecret(TPM_RH_ENDORSEMENT), AES-128-CFB, no scheme, the
  exponent written as 0, and a 2048-bit modulus (`structures.check_endorsement_key`). A TPM derives a primary key from its
  endorsement seed and the whole template, so it has one key of this template, and the profile gives that key one
  certificate index. Keys of the same shape with another unique value can be made by a PC's owner, but no maker certifies
  them, so they cannot give `met`. The high-range RSA 2048 template H-1 (certificate at 0x01C00012) is a different key: it
  sets userWithAuth (objectAttributes 0x000300F2) and its authPolicy is PolicyB (TCG EK Credential Profile 2.6, Tables 2
  and 4), so the comparison refuses it. One TPM therefore has one key the verifier takes, and one pseudonym.
- **Why:** it makes the protocol's statement true without asking the attester for anything it can withhold. A TPM can
  always choose not to show a key, so "the pseudonym of the RSA key when the TPM has one" cannot be enforced; taking only
  that key can.
- **Rejected alternatives:**
  1. Naming the EK's kind in the result and leaving the choice to each relying party: every relying party would have to
     know to do it, and the development verifier's own statement would stay false.
  2. One pseudonym over all EKs of a TPM: nothing ties two EKs of one TPM together for a verifier.
  3. Taking ECC EKs only when the TPM has no RSA EK: the verifier cannot see what a TPM has.
- **Consequences:** a third-party agent that sends an ECC EK, or an RSA EK of another template (the high-range H-1, for
  example), gets an error at session start. TGOS's agent is not affected, by construction: `tpm2_createek -G rsa` without
  `-t` builds the default L-1 template (tpm2-tools `tools/tpm2_createek.c`: "rsa" maps to the L-1 attributes and policy,
  with a unique of 256 zero bytes), and a TPM returns the template's fields unchanged in the key's public area. Whether
  the maker's certificate is for that key was checked before D-123 too. On the development PC's Intel PTT the agent's key,
  made this way, matched the maker's RSA certificate and gave `met` (PHYSICAL, E-142 and E-146, before D-123), so that
  TPM's certified RSA key is the L-1 key. On 2026-12-16 the check itself accepted that key's template fields (PHYSICAL,
  E-280, above); the modulus is not recorded. A TPM whose maker certified no L-1 RSA EK cannot attest, and a TPM with only ECC EK
  certificates would be refused. No such TPM is known, but only one physical TPM has been looked at (the development PC's
  Intel PTT, whose RSA 2048 certificate sits at 0x01C00002, the L-1 index). After `TPM2_ChangeEPS` (an
  endorsement-hierarchy clear) the new L-1 key is not certified, as before.
- **Evidence:** E-246, [tests/test_tpm_identity.py](../tests/test_tpm_identity.py),
  [record](../evidence/fixes/tpm-identity/README.md). The template values come from the TCG EK Credential Profile for TPM
  Family 2.0, version 2.6 (the PDF named Revision 23, 16 July 2024, SHA-256 `2d184f9d858f0ab6df54a092883b9db9b01bea2fe7e310f26b542b0fb4eb54fe`), Table 2 (L-1) and
  Table 4 (H-1).

### D-124

**K-10 refuses GRUB's unmeasured paths: the words `gfxterm` and `normal_exit` in PCR 8, and an initrd not on the kernel's local device (2026-12-16)**

- **Status:** accepted. UNIT: the genuine 0.1.8 lab boot (VIRTUAL vector) changed event by event, through `evaluate()` and
  the real verifier (`tests/test_audit4_boot.py`, E-250). What GRUB does was read in Fedora 45's GRUB source (rhboot
  `fedora-45`); no GRUB ran, and that Fedora's signed `grubx64.efi` keeps rescue mode open and has `gfxterm`, `gfxmenu` and
  `http` built in is from memory (THEORETICAL). *Later:* VIRTUAL for `gfxterm` and rescue mode (E-252, [lab record](../evidence/fixes/audit4/lab/README.md)):
  in a lab VM under Secure Boot, 0.1.8's GRUB switched to `gfxterm` on `terminal_output gfxterm`, and `normal_exit` opened `grub rescue>`. One real PC's PCR 8 list is recorded, and K-10 did not refuse it (E-282,
  PHYSICAL, [record](../evidence/physical/attest-dev-2026-12-16/README.md): the development PC's 0.1.8, with greenboot's lines). Other PCs, and a GRUB that uses
  `gfxterm`, are **[UNTESTED]**.
- **Context:** K-10 ([D-106](#d-106), KI-147) passes when, after the kernel's command line, GRUB ran one `initrd` command
  and PCR 9 shows the published initrd. That shows that the `initrd` command gave the files to the kernel only if GRUB
  reads files after the kernel solely inside commands that it measures. The fourth audit (B4-1) and its review (RA4-1)
  found two ways in which GRUB does not: (1) with the graphical terminal and the variable `theme`, the menu code opens the
  theme file, measured into PCR 9, with no PCR 8 command; (2) `normal_exit` ends normal mode, and GRUB's rescue mode
  then runs commands (`terminal_output gfxterm`, `load_env -f FILE`, `boot`) without measuring them. With either, a
  failing `initrd` followed by an unmeasured read of the published file and an unmeasured `boot` started the kernel
  without an initrd while K-10 passed ([KI-149](known-issues.md)). B4-2 added that GRUB never measures files on the
  `memdisk` and `proc` devices.
- **Decision:** K-10 fails when any PCR 8 command has the word `gfxterm` or `normal_exit`
  (`measured.UNMEASURED_PATH_WORDS`, `bootfiles.unmeasured_path_problem()`), when an `initrd` argument is on another
  device than the kernel image of the paired `linux` command, on `memdisk` or `proc`, and when the kernel image or an
  argument is on a network device (`http`, `https`, `tftp`, `pxe`).
- **Why:** both words are measured before they act. In normal mode GRUB measures each command after it has expanded the
  words (`script/execute.c`), so a variable, a function or `eval` cannot hide them; `gfxterm` is the only terminal with a
  full-screen menu, and it starts disabled because the EFI console registers first; `normal_exit` is the only command
  that ends normal mode. TGOS's boot uses neither, nor a network, nor another device for its initrd (GRUB's BLS entries
  and TGOS's own write `($root)` before both files).
- **Rejected alternatives:**
  1. Reading the PCR 9 labels to find which code read the file: they are not covered by the digests.
  2. Refusing only `terminal_output gfxterm`: `insmod gfxterm`, `--append` and rescue mode show that the word, not the
     command, is what can be checked.
  3. Evidence from the initrd itself, measured before any code of the PC's owner runs (a TGOS initramfs that extends PCR 11, as
     D-115 plans for the deployment): it would not depend on GRUB's paths at all, but it needs a TGOS-built initramfs,
     which no release has. It stays the long-term answer.
- **Consequences:** a PC whose GRUB configuration selects `gfxterm` (for example in its `console.cfg`, `user.cfg` or
  `custom.cfg`) or runs `normal_exit` fails K-10 and is `not_met` in Protected Gaming Mode, even when it boots honestly; the
  remedy is to remove that line. A boot from a network is never `met` in Protected Gaming Mode. The rule rests on the two
  paths found: GRUB's source was not searched exhaustively, so another unmeasured reader may exist (KI-149, open).
  Amended (E-253): a search found a third one, the variable hooks that a `for` loop triggers without a measurement
  ([KI-150](known-issues.md)); [D-125](#d-125) makes K-10 independent of finding them.
  GRUB's menu editor boots even when the last command failed (review RA4-3), so an `initrd` that fails after it measured
  its files (review RK-3) would boot without one; that needs an allocation to fail and was not shown.
- **Evidence:** E-250, [tests/test_audit4_boot.py](../tests/test_audit4_boot.py),
  [record](../evidence/fixes/audit4/README.md), [audit](../evidence/audit-2026-12-16-4/README.md).

### D-125

**K-10 requires a command line on which a kernel started without its initrd cannot reach user space (2026-12-16)**

- **Status:** accepted. UNIT: the genuine 0.1.8 lab boot (VIRTUAL vector) changed event by event, through `evaluate()` and
  the real verifier (`tests/test_k10_root_without_initrd.py`, E-253). What GRUB and the kernel do was read in their
  sources (rhboot/grub2 `fedora-45`, Linux 7.3); no GRUB or kernel ran (THEORETICAL). *Later:* VIRTUAL for the kernel's side with
  `root=UUID=` (E-252): 0.1.8's kernel without its initrd panicked before user space; the GRUB readers (the `for` loop, hooks) were not run. The kernel build options it rests on
  were read from the published 0.1.7 and 0.1.8 images. One real PC's measured `root=UUID=` line is recorded, and K-10 did
  not refuse it (E-282, PHYSICAL, [record](../evidence/physical/attest-dev-2026-12-16/README.md)). Other PCs are **[UNTESTED]**.
- **Context:** K-10 shows that GRUB measured the published initrd after the kernel, and that its one `initrd` command
  after the kernel's command line named the right number of files. It cannot show that this command gave the files to
  the kernel, because GRUB also reads files outside measured commands: its graphical menu and its rescue mode
  ([KI-149](known-issues.md), [D-124](#d-124)), and the write hooks of `prefix`, `lang`, `locale_dir` and
  `secondary_locale_dir`, which a `for` loop triggers without any measurement ([KI-150](known-issues.md)). An `initrd`
  command that fails, such a read of the published file, and an entry whose last statement runs no command start the
  kernel without an initrd while K-10 passes. Whether that matters depends on the kernel: with `root=PARTUUID=` or
  `/dev/...` it mounts the root file system itself and runs its init, and on x86 `initrd=` or `initrdmem=ADDR,SIZE`
  give it an initrd from memory when the boot loader passed none.
- **Decision:** K-10 fails unless the measured command line has at least one `root=`, every `root=` is `UUID=...` or
  `LABEL=...`, every `rootfstype=` names only btrfs, xfs or ext4, and neither `initrd=` nor `initrdmem=` is among the
  kernel's parameters (before a bare `--`) (`bootfiles.initrd_bypass_problems()`). A GRUB boot whose command line is not
  known does not pass.
- **Why:** the kernel cannot resolve a file system UUID or label (Linux 7.3 `block/early-lookup.c`: only `PARTUUID=`,
  `PARTLABEL=`, `/dev/...` and device numbers; `init/do_mounts.c`: `/dev/nfs`, `/dev/cifs`, `/dev/ram`, `mtd`, `ubi`).
  Without an initrd it has no `/init` (TGOS's kernel is built without an initramfs of its own), so it calls
  `prepare_namespace()`, cannot mount its root and panics before any program runs. Nothing is then left to answer a
  challenge with that boot's PCRs. The rule closes every path that starts the kernel without its initrd, found or not
  (KI-147's RK-3 and RA4-3, KI-149, KI-150), and TGOS's own entries already meet it (the installer writes
  `root=UUID=`).
- **Rejected alternatives:**
  1. Finding and refusing each unmeasured reader in GRUB: the `for` loop leaves nothing in PCR 8 to refuse, and a search
     cannot prove that no other exists.
  2. The order of events across PCRs (PCR 9's read before or after PCR 8's `initrd`): the TPM binds each PCR's sequence,
     not their order in the log, so an attester can reorder them.
  3. Accepting more `root=` forms that need the initrd (`/dev/mapper/...`, `/dev/disk/by-uuid/...`): they are refused
     for now because the kernel's name lookup for `/dev/...` was not read for every case; TGOS never writes them.
- **Consequences:** a PC whose boot entry names its root another way (an LVM name, `PARTUUID=`) fails K-10 and is
  `not_met` in Protected Gaming Mode; K-10's remedy text says so. The rule rests on the kernel's build: a TGOS kernel
  with a built-in initramfs, a built-in command line or an embedded bootconfig would undo it, so a release's kernel
  configuration is checked: since E-254 the image build (`check_image_root`) and `tools/bootfiles.py add` refuse a kernel
  whose `usr/lib/modules/<version>/config` says it was built that way, or that names the options otherwise than Kconfig
  does (`bootfiles.kernel_config_problems()`; 0.1.7, 0.1.8 and the next bases pass,
  [record](../evidence/fixes/ki150/README.md#the-build-gate-e-254)). The file is the kernel package's record of its
  build, not read out of vmlinuz. The development PC's protected entry names its root `root=UUID=` (PHYSICAL, E-280's
  [cmdline](../evidence/physical/first-start-0.1.8-2026-12-16/raw/cmdline.txt)), so the rule fits it. The for-loop read
  itself stays invisible to K-10. The lasting answer stays evidence from the initrd itself
  (D-115).
- **Evidence:** E-253, [tests/test_k10_root_without_initrd.py](../tests/test_k10_root_without_initrd.py),
  [record](../evidence/fixes/ki150/README.md). *Later:* E-252 (VIRTUAL, [lab record](../evidence/fixes/audit4/lab/README.md)): 0.1.8's kernel, started from
  GRUB's editor without the `initrd` line, panicked with "VFS: Unable to mount root fs" 0.5 s in, before user space.

### D-126

**The image build refuses a kernel built without an option that a check's PASS takes for granted (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_kernel_build_facts.py`, E-255). The full configs of 0.1.7, 0.1.8 and the bases
  of the next build pass ([run](../evidence/fixes/kernel-build-facts/real-configs.txt)). The options' effects were read
  in the Linux 7.3 source, not booted.
- **Context:** K-2, K-3, K-4, K-5 and IO-1 count in the verdict on measured words: `module.sig_enforce=1` and
  `lockdown=integrity`, `sysctl.kernel.kexec_load_disabled=1`, `lsm=...,bpf`, `intel_iommu=on` and
  `amd_iommu=force_isolation`. K-8 is shown and reads `nokaslr`. A kernel built without the matching feature ignores the
  word without a sound, and no measurement shows how a kernel was built (threat model R14). So each of these checks
  rests on the build. The 7.3.5 kernel was checked by reading its config once; after that, nothing checked a new kernel.
  The image build checked two options in `image/build/gen-kargs.py`.
- **Decision:** `bootfiles.KERNEL_CONFIG_CHECKS` names, for each such check, the option and the value it needs:
  - `CONFIG_MODULE_SIG=y` (K-2);
  - `CONFIG_SECURITY_LOCKDOWN_LSM=y` and `CONFIG_SECURITY_LOCKDOWN_LSM_EARLY=y` (K-3, which does not ask for `lockdown`
    in `lsm=`);
  - `CONFIG_SYSCTL=y` (K-4: `proc_sysctl.c`, which applies `sysctl.*` boot words, is built only with it in Linux 7.3);
  - `CONFIG_BPF_LSM=y` (K-5);
  - `CONFIG_INTEL_IOMMU=y` and `CONFIG_AMD_IOMMU=y` (IO-1);
  - `CONFIG_RANDOMIZE_BASE=y` (K-8).

  `kernel_config_problems()` refuses a kernel whose `usr/lib/modules/<version>/config` differs. So
  `check_image_root()` stops the image build, and `tools/bootfiles.py add` does not publish the kernel (E-254's paths).
  Every other `CONFIG_` option that `src/tgos/` or `image/build/*.py` names is in `KERNEL_CONFIG_NOT_GATED`, each with
  its reason. A test fails on a name that is in neither table.
- **Why:** a release's kernel then has what the checks assume, and a base change that drops one of these options stops
  at the build instead of turning those checks' PASS into a claim the kernel does not keep. Most options the code names
  need no gate: without them a check fails (the IMA options, the TPM drivers), or the check asks for an explicit word,
  so the option's default does not count (`INTEL_IOMMU_DEFAULT_ON`, `LOCK_DOWN_IN_EFI_SECURE_BOOT`).
- **Rejected alternatives:**
  1. Gating `CONFIG_IMA_DEFAULT_HASH="sha256"`. The seal reads the boot_aggregate's algorithm from the log and takes
     only SHA-256, -384 or -512, so another default fails closed. A gate would refuse a sha384 kernel for no reason
     (review RF-1).
  2. A verifier-side check of the build: the verifier sees only digests. The published list (`boot-files.json`) is the
     place where a kernel is accepted, and `tools/bootfiles.py add` now runs this gate before it names one. The two
     kernels the list names today (7.3.5 of 0.1.6 and 0.1.7, 7.3.6 of 0.1.8) pass it.
  3. Reading the options out of vmlinuz (`CONFIG_IKCONFIG=y`): it needs the kernel's zstd payload to be unpacked. The
     config file and vmlinuz come from one kernel-core package, so this stayed a later step (E-254's RG-3). Done since
     E-371: the file is taken only when it equals the config inside the kernel ([D-132](#d-132)).
- **Consequences:** a base whose kernel drops one of these options stops the image build, and the base cannot be
  published until the option is back or the check is changed with a new decision. A `CONFIG_` assumption written in
  the code without its name escapes the scan. The image's own `gen-kargs.py` keeps its two checks, so they now run
  twice.
- **Evidence:** E-255, [tests/test_kernel_build_facts.py](../tests/test_kernel_build_facts.py),
  [record](../evidence/fixes/kernel-build-facts/README.md).

### D-127

**A version is released only when its kernel has been examined (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_examined_kernels.py`, E-256). The kernels of 0.1.6, 0.1.7 (7.3.5-ogc3.1) and
  0.1.8 (7.3.6-ogc4.1) have their three tables, and their headers name the listed kernels.
  So has the kernel of the version after 0.1.9 (7.3.9-ogc1.1, E-479).
- **Context:** K-6 is a reject list: a command-line word TGOS has not reviewed passes. Its completeness rests on three
  examinations of the kernel itself, kept as fixtures in `tests/fixtures/kernel/`: the words the kernel looks up outside
  its parameter tables (`early-words-<kver>.tsv`), its initcalls, for `initcall_blacklist=` (`initcalls-<kver>.tsv`), and
  every parameter that changed a protection when the kernel was booted with it (`param-effects-<kver>.tsv`). The tests
  that check the policy against them run over the fixtures that exist. On the protected entry, K-10 accepts any kernel in
  `data/reference/boot-files.json` that is not withdrawn ([D-106](#d-106)). So a base change could list a new kernel, and
  K-6 would judge its command line with lists made for an older kernel, and no test about K-6 failed. On a copy of `dev`
  with a made-up kernel listed for 0.1.8, only tests that pin the list's size failed
  ([run](../evidence/fixes/examined-kernels/README.md)).
- **Decision:** a unit test fails when an entry of the list that is not withdrawn has no fixtures for its kernel, unless
  every release the entry names is a version (`N.N.N`) that `release/tested-images.json` does not hold yet. It fails,
  too, when the fixtures' headers name another kernel: the early-words header must name the entry's `vmlinuz_sha256`, the
  initcalls header the same `System.map` digest as the early-words header, and the param-effects header the kernel's
  version, as a whole word. Empty, cut-off, malformed or linked fixtures fail. An entry with no release name, or with a
  name that is not a version, is held to the rule, because K-10 does not read `releases` when it accepts a kernel
  (review RK-1).
- **Why:** the unit tests run on every pull request and every push to `main` (`.github/workflows/tests.yml`), so the
  change that adds a version to `tested-images.json` fails them when its kernel has not been examined. With the rule,
  K-6's completeness checks run on every released kernel, and those checks are the reason K-6's PASS means anything for
  that kernel. Nothing makes the tag itself wait for a green run (review RK-2); the release steps do. The exemption for untested versions lets a base change land on `dev` before the lab has swept
  the new kernel, so developer builds are not held up.
- **Rejected alternatives:**
  1. Holding every listed kernel to the rule, including those of untested versions. The sweep boots the kernel once per
     word in the lab, which takes hours, and the image build needs the new kernel in the list
     (`check_image_root`). A base change on `dev` would then wait for the lab.
  2. A check in `tools/bootfiles.py add`. The fixtures belong to the tests; the tool would have to read them, and the
     release step that matters is the one that adds the version to `tested-images.json`.
  3. Comparing the fixtures with the kernel's machine code in the unit tests. That needs the kernel's files, which are
     in the lab only (`tests/test_round4c.py::test_cover_early_words_fixture_matches_the_kernel` does it there). The
     unit tests bind the fixtures to the listed kernel by the digests in their headers only.
- **Consequences:** the release of a version on a new kernel needs the three tables first (docs/build-and-test.md,
  "Changing the base"). Developer builds on `dev` accept an unexamined kernel until then. The user space's keys
  (`userspace-keys-*.tsv`, per image version) are not covered by this rule; 0.1.6 and 0.1.7 have no table of their own.
  The tables still have the sweep's limits (threat model, section 5).
- **Evidence:** E-256, [tests/test_examined_kernels.py](../tests/test_examined_kernels.py),
  [record](../evidence/fixes/examined-kernels/README.md).


### D-128

**A relying party can require the verdict and single checks when it checks a result (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_verify_result_require.py`, E-261), also on the real verifier's signed results for
  the genuine 0.1.8 boot vectors (a simulated TPM, VIRTUAL vectors).
- **Context:** `tgos verify-result` exits 0 for any authentic and current result, whatever its verdict. A relying party
  that wants more reads the JSON itself. The verdict alone does not say that an unchanged TGOS release booted: a start
  without `tgos.mode=protected` is judged like any distribution ([D-009](#d-009)), K-10 does not apply there, and PM-1 is
  not counted. The threat model's advice (R10) was "ask for K-10 = pass and PM-1 = pass", with no tool that asks.
- **Decision:** `--require-met` needs the verdict `met` and `hardware_trust` `physical`. `--require-pass CHECK`, once per
  check, needs the check in the result's `checks` exactly once, with the status `pass` exactly, on the basis `measured`,
  `tpm` or `measured+attester-reported`. Anything else is exit 1: a missing or repeated check, `warn`, `n/a`, `unknown`,
  another spelling, or a pass on the basis `attester-reported` or `runtime`. An option value that is not one check's id is
  exit 2, as an empty `--challenge` (KI-137). The requirements are read only after the signature, the pinned key and the
  lifetime. Without them, the command behaves as before.
- **Why:** a pass on the attester's own report proves nothing ([D-023](#d-023)): the attester can add a failure, never a
  pass. `measured+attester-reported` is a measured request whose report can only fail it, so its pass is the measured
  one. A repeated check is refused because a reader that keeps the first copy and one that keeps the last would disagree.
- **Rejected alternatives:**
  1. One option for "an unchanged TGOS release" (PM-1 and K-10). The set changes when K-11 counts ([D-121](#d-121)); a
     relying party that names the checks knows what it asked for.
  2. Making exit 0 mean `met`. Scripts that check only the signature would change meaning without notice.
  3. Requiring the TPM with every `--require-pass`. A check's pass is a fact about the boot; the TPM is a separate
     requirement (`--require-met`). Instead the output names `hardware_trust` when `--require-pass` comes without
     `--require-met` (review RR-1: K-10 and PM-1 pass on a software TPM's consistent log).
- **Consequences:** an unchanged TGOS release, started from its protected entry, on a physical TPM is
  `--require-met --require-pass PM-1 --require-pass K-10` ([attestation-protocol.md](attestation-protocol.md#5-round-trip-2--evidence-submission),
  [threat-model.md](threat-model.md) R10). `--require-pass K-11` asks for the measured deployment before the verdict
  counts it; no published release passes it yet. The signed verdict line at the end of the output still prints the
  verifier's own words unshortened, as before.
- **Evidence:** E-261, [tests/test_verify_result_require.py](../tests/test_verify_result_require.py),
  [record](../evidence/fixes/verify-result-require/README.md).

### D-135

**TGOS counts the next starts of the running version at every shutdown with nothing loaded, so that GRUB starts the previous version after four starts that stop before greenboot's check**

- **Status:** accepted; UNIT (E-273, [record](../evidence/fixes/count-next-starts/README.md)); VIRTUAL in a lab VM on `cb3eb86`, one run
  of each step ([records](../evidence/fixes/count-next-starts/vm-e273/README.md)): the count, four stopped starts and four failed
  checks each ending in the previous version, and a menu choice kept for one start when both entries have this code. With 0.1.8 as
  the second entry, a choice of it in the boot menu during a count makes 0.1.8 the default (its greenboot takes the count for GRUB's
  fallback). On a PC it is **[UNTESTED]**. It widens [D-112](#d-112) from an update's first starts to every version's next starts.
- **Decided:** 2026-12-16 (E-273), for [KI-151](known-issues.md), after the security audit had
  agreed.
- **Context:** since [D-115](#d-115) (`dev`, E-258) a Protected Gaming Mode start that cannot check or measure the system's files
  stops in the initrd: systemd freezes, or the measuring unit restarts the PC. Examples are a changed composefs image, files whose
  fs-verity was taken away, and a TPM that refuses every PCR extension. D-112 counts only the first starts of an update. A version that
  ran well and then stops (a changed file, a damaged disk) was started again at every restart; E-231 C saw 7 rounds in 181 s once
  systemd restarted instead of freezing (VIRTUAL).
- **Decision:**
  - A unit, `tgos-count-next-starts.service`, runs `tgos-failed-updates arm-next` at every shutdown (`ExecStop=`). It stops before
    `ostree-finalize-staged.service` and `bootc-finalize-staged.service`, while ostree's mark of a loaded update is still there. It is
    ordered against no unit with default dependencies, because with `Before=basic.target`, as ostree's own unit has it, that would make
    a cycle.
  - `arm-next` writes greenboot's trigger with the id of the version that starts next, `boot_counter` (greenboot's setting plus one:
    four starts), `boot_success=0` and `tgos_counted=running:<id>`. It does so only when all of these hold:
    - nothing is loaded for the next start (a loaded update stays `arm`'s, D-112);
    - greenboot's check passed in this start (`record`'s note, as for `arm`);
    - no count runs and greenboot's trigger is not set;
    - bootc's status says which deployment is the boot menu's first entry, the next start. That is the running one, or bootc's entry
      of the previous deployment when it sorts ahead (`rollbackQueued`): the running one was chosen in the boot menu, or
      `ujust tgos-updates back` made the other one the next start. Counting the first entry then too keeps a choice in the menu from
      ending the protection against the loop (the release review). Nothing is counted when a deployment of another
      stateroot exists, because bootc's status does not say where it sorts.
  - It names the version from bootc's status alone, as greenboot does: bootc's image digest, or the deployment's checksum where bootc
    names no image (local rpm-ostree changes). rpm-ostree's service cannot be started during a shutdown. The two checksums are the same
    value: bootc's `ostree.checksum` and rpm-ostree's `checksum` are both the deployment's commit
    ([sources](../evidence/fixes/count-next-starts/sources/)).
  - A start that passes greenboot's check ends the count, as for every count.
  - After four starts that do not, GRUB's part of greenboot starts entry 1, the previous deployment. greenboot sees another deployment
    than its trigger's and makes the running one the default (its own fallback step). `record` then tells the person at the login
    (kind `start_count_ended`). It does not put the version on D-036's list.
  - When the counted starts reach greenboot's check and fail it, greenboot goes back by itself at the end of the count, because its
    trigger is set. greenboot removes `boot_counter` and its trigger then, not `tgos_counted`; `unfinalized` keeps arm-next's name while
    nothing counts, and `record` reads it after greenboot's way back too. That version is told and not listed either, because it passed
    the check on this PC before the count (review R-1).
  - `unfinalized` keeps a choice in the boot menu a choice for one start. While the count runs, GRUB starts another entry by itself
    only when the count ends. So when the previous version runs and `boot_counter` is not `-1`, it clears the trigger and the count,
    and greenboot does not make that choice the default.
- **Rejected alternatives and why:**
  1. A count without greenboot's trigger. At the end of the count GRUB starts the previous version for one start, and greenboot's
     passing check clears the count. The next shutdown counts again, so the PC goes through four failed starts at every restart.
  2. Put the version on D-036's list, as D-112 does. A count can also end without a fault: four starts switched off before the check,
     or GRUB's "UEFI Firmware Settings" entry chosen four times. The next update would then skip a version that works. Unlisted, the
     next update can bring the version again. If its starts fail then, `arm`'s count of that update lists it. The same holds for a
     version whose counted starts fail greenboot's check (review R-1): it passed that check on this PC before, so the fault may lie in
     this PC's state rather than in the version. The cost is at most one more count of four starts when the next update brings it again.
  3. Fall back to General mode of the same version. That would cover a PC-wide fault too, such as a TPM that refuses every extension.
     But it leaves Protected Gaming Mode, and with it the games that need it, for faults that the previous version does not have. It
     also needs a second counter in GRUB's own script. The boot menu stays the way out there.
  4. Count only Protected Gaming Mode starts. GRUB counts before the menu, so it cannot tell them apart. A General start that stops is
     worth counting as well.
  5. Ask rpm-ostree, as `unfinalized` does at the start. Its service cannot be started during a shutdown, so PCs with local rpm-ostree
     changes would never be counted.
- **Consequences:**
  - Every start of a TGOS version on a PC whose greenboot check passes is counted. The cost of D-112 now applies to every version: four
    starts in a row that end before the check passes put the PC on the previous version. Examples are the power button pressed at the
    login screen four times, power cuts, or the firmware-settings entry. Every pass through GRUB counts, also a start of another
    system from GRUB's menu. Windows started from the firmware's own boot menu, or with the program `boot-windows` (UEFI BootNext), does not
    pass through GRUB and is not counted (**[UNTESTED]**: `boot-windows` itself is untested on TGOS,
    [install-and-recovery.md](install-and-recovery.md)). The person is told at the login.
  - Counted starts measure more GRUB commands into PCR 8 (`decrement boot_counter`, `save_env boot_counter`, the expanded
    `[ -n 4 -a 0 = 0 ]`), all before the kernel load. K-10 and MB-2 do not count them (the security audit read `_pcr8_grammar`). That a
    counted protected start still gives K-10's PASS and the verdict `met` had to be shown before a release carried this change,
    because from then on every protected start is a counted one. A VM can only give `met_on_virtual_tpm`; how a release meets
    this is [D-140](#d-140). Shown for 0.1.9 (E-492) and 0.1.10 (E-497) on the development PC (PHYSICAL, one start each).
  - greenboot's way back after four failed health checks now also works for a version that is not a new update, because its trigger is
    set. Before, greenboot stopped at "Boot counter exhausted but no rollback trigger set - manual intervention required" and stayed on
    the failing version. Such a version is told and not listed (above).
  - A freeze ends the start only when someone presses the power button, until the initramfs restarts instead of freezing.
    `CrashAction=reboot` is added to 99tgos-pin on top of this (D-115). *Later:* done on `dev` (E-262, UNIT): the initrd restarts,
    and the restart is counted.
  - Not covered, and still loops: the first start after an install (nothing counted it yet), a PC whose greenboot check never passes,
    and a fault that the previous version shares (a TPM that refuses every extension, ostree objects without fs-verity that both versions
    use). With a count running GRUB keeps starting the previous version (`boot_counter=-1`). The boot menu's General entry is the way
    out ([install-and-recovery.md §7](install-and-recovery.md#7-recovery)).
  - After `ujust tgos-updates back` the older version starts next and is counted. If its starts stop four times, GRUB starts the
    newer one, greenboot makes it the default, and the newer one comes off D-036's list, because it started healthy.
  - Two deployments of one image on the bootc path share greenboot's id (an update of kernel parameters). At the end of the count
    greenboot sees its own id and makes nothing the default. The running entry starts, the next shutdown counts nothing (it is not the
    first entry), and the stopping entry starts again without a count. That is as before.
  - An update that is loaded during the shutdown, after `arm-next` looked, starts with the count of the version before it
    (THEORETICAL; the updaters are stopped by then).
  - The same happens when an update is loaded, and the PC shut down, before a counted start's check passed (review R-5). `arm` counts
    nothing then (it needs a passing check, D-112), greenboot's trigger names the update, and the count goes on with it. When that
    count ends, `tgos_counted` still names the version before, so `record` tells GRUB's choice (`not_started`) and does not list the
    update; the next update can load it again. Before this change the update's starts were not counted at all (THEORETICAL).
  - If the previous version's own check fails after the fallback (review R-6), `boot_counter=-1` stays, because greenboot clears it only
    after a passing check, and its trigger is gone. GRUB then starts entry 1 at every start, which after greenboot's fallback step is the
    version whose starts stopped. The PC loops on it as before this change, until a check passes; the boot menu is the way out. This is
    D-112's case too (E-224, review F5).
  - TGOS's GRUB block (`custom.cfg`, read by `41_custom.cfg`) comes after `08_greenboot.cfg`. So a pending one-shot choice
    (`tgos mode general`, GRUB's `next_entry`) wins over `default=1` at the start where a count ends (review R-7). That start runs the
    counted version's General entry (`tgos-general-0`, the default deployment's). It is the same deployment, so greenboot sees its
    trigger's id, its check passes and the count ends without a way back. The person chose that start; the next protected start is
    counted again. Read in the configuration, not run.
- **Evidence:** E-273; `image/files/usr/libexec/tgos/tgos-failed-updates`,
  `image/files/usr/lib/systemd/system/tgos-count-next-starts.service`, `image/build/build.sh`, `src/tgos/dashboard/notice.py`,
  `tests/test_unfinalized_trigger.py`, `tests/test_failed_updates.py`, `tests/test_login_notice.py`,
  [record](../evidence/fixes/count-next-starts/README.md).

### D-129

**The IOMMU domain type lock is set in TGOS's initramfs, and K-11 shows it (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_pin_initrd_scripts.py`, E-264). VIRTUAL: in a lab VM on `cb3eb86` (one run of
  each case, [records](../evidence/fixes/initrd-rawio-lock/vm-e264/README.md)) the initrd dropped the capability from
  PID 1 (re-exec 0.43 s), no user-space process had it early in the real root, the lock held with the real root's unit
  masked (PM-2 fails, `not_met`), and General starts kept it. One start of the same build in E-273's case measured
  `unpinned:rawio-holder`, a torn read of `/proc` fixed by E-370 ([KI-153](known-issues.md)); 20 protected starts of
  `c0e5c10`, which has the fix, were all pinned ([records](../evidence/fixes/status-torn-reads/vm/README.md)). Not on a PC.
- **Context:** on a Protected Gaming Mode start, `tgos-protected-hardening.service` removes `CAP_SYS_RAWIO` from PID 1's
  capability bounding set right after the switch to the real root. Without that capability, nobody can give an IOMMU
  group an identity domain at runtime, so a device without a driver, such as a DMA card, cannot read memory past the
  IOMMU ([R2](threat-model.md); [INV-13](security-invariants.md#inv-13)). Root can mask that unit in the real root's
  `/etc` for the next start. The verifier then has only the attester's own report (PM-2), and a lying agent reports
  `ok`. The drop was not measured.
- **Decision:**
  - The initrd module `99tgos-pin` gets `tgos-rawio-lock.service`. On starts whose command line has `tgos.mode=protected`
    in systemd's reading, it writes the same `CapabilityBoundingSet=~CAP_SYS_RAWIO` drop-in into `/run` and runs `systemctl
    daemon-reexec` in the initrd. It runs before `systemd-udevd`, udev's trigger, dracut's hooks and the boot splash, and
    it waits for no device.
  - PID 1 keeps its bounding set through the switch to the real root (execve), and a capability that left the bounding
    set comes back only with a new boot. So nothing in the real root's `/etc` can undo the drop.
  - `tgos-measure-deployment` measures the deployment as pinned only where no running thread holds the capability in any
    of its five sets (bounding, permitted, effective, inheritable, ambient), PID 1 included, and the kernel's usermode
    helpers do not get it. Otherwise it measures `tgos-deployment:unpinned:rawio` or `:rawio-holder` and logs which
    thread held it. Kernel threads and ended threads are skipped, a set that cannot be read counts as the capability, and
    the scan runs twice, so the child of a process that ended during the first pass is seen in the second.
  - Only the pinned initrd's own programs have run when the scan runs, so it looks for an honest process started before
    the lock, not for one that hides.
  - Every later process descends from one that was checked, and the usermode helpers are covered by their own set. So
    K-11's pass shows that, from the measurement to the end of this boot, no process gets the capability that the kernel
    asks for before it changes an IOMMU group's type.
  - A failed drop does not stop the start: the real root's unit tries again, and K-11 shows the deployment as unpinned.
  - Every boot-files entry marked `pins_deployment` must come from an initramfs with this check. K-11 cannot tell the
    difference, because the pinned word is the same, so this is a rule for the lab run that sets the mark (D-121's point
    4 names it). No entry is marked yet.
- **Why:** the initramfs is TGOS's own and K-10 identifies it by its PCR 9 digest, while the real root's `/etc` is
  measured nowhere. The check sits in the measurement that K-11 already reads, so the verifier needs no new rule and no
  new PCR 11 word.
- **Rejected alternatives:**
  1. A PCR 11 word of its own for the lock. An early word needs the TPM device, which needs udev, which must start after
     the drop (an ordering cycle). A late word changes K-11's sequence for every verifier.
  2. Only the drop-in in `/run`, read by the real root's PID 1. A drop-in of the same name in `/etc` masks it, and a later
     one gives the capability back.
  3. The drop in the initrd's own `system.conf`. General and protected starts share one initramfs, and General keeps
     stock behaviour ([D-009](#d-009)).
  4. PM-2 on a measured basis now. K-11 is shown and not counted ([D-121](#d-121)), and no published initrd passes it.
     PM-2 stays as it is until K-11 counts.
- **Consequences:**
  - The boot splash (`plymouthd`), which lives on into the real root, now starts without the capability. That removes
    PM-2's one regular holder (seen in the lab VM: `plymouthd` ran without it; the splash on screen was not captured).
  - Programs in the initrd that send raw SCSI or ATA commands lose them on protected starts. udev in the real root
    already runs without them there. udev's `ata_id` in the initrd may then give SATA disks no serial, and so no
    `/dev/disk/by-id/ata-*` names there **[UNTESTED]**. The protected entry names its root by UUID or label (D-125).
  - The health of SATA disks ([D-056](#d-056)) can no longer be read in the real root: `tgos-disk-health` there has no
    capability either. So the initrd reads it just before the lock (`tgos-initrd-smart.service`, the same `smartctl`
    command, limits and sandbox as D-056's unit), its answers go to `/run/tgos-initrd-smart`, and `tgos-disk-health` in
    the real root judges them and writes the same result file (found in the release review of PR 178). The disks
    are there before udev: `ahci`, `libata` and `sd_mod` are built into the kernel, and the kernel ends its asynchronous
    probing before it runs the initrd's init. A disk behind a controller that only udev loads is not read ("unknown"). The
    reads delay udev and the boot splash, at most about 12.5 s when disks do not answer. A `smartctl` left waiting in the
    kernel still holds the capability when the deployment is measured, so the start is measured as unpinned (fails closed).
    In the lab VM a disk on an AHCI controller was read in the initrd in 0.10 s, and the result said `"source":
    "initramfs"` (VIRTUAL); a sleeping disk and a PC were not tried.
  - Protected Gaming Mode has no debugfs or configfs. systemd's `sys-kernel-debug.mount`,
    `sys-kernel-tracing.mount` and `sys-kernel-config.mount` have `ConditionCapability=CAP_SYS_RAWIO`, which PID 1 no
    longer has, so they are skipped (seen in the lab VM; new against 0.1.8, where the lock came after them). For these two that is
    kept: under `lockdown=integrity` debugfs already refuses every file that can be written or has `ioctl` or `mmap`
    (`LOCKDOWN_DEBUGFS` is an integrity reason), so what is lost is its read-only files and configfs (USB gadgets, storage
    targets), all root's. (For the version after 0.1.10 root cannot mount it by hand there either: [D-348](#d-348).) No game or gaming tool known to TGOS needs them; LACT, CoreCtrl and MangoHud were not checked
    **[UNTESTED]**. They stay in General mode. A line is kept for the 0.1.9 release notes.
  - tracefs is mounted again since E-358 (KI-228): `sys-kernel-tracing.mount.d/20-tgos-protected.conf` asks for
    `CAP_SYS_ADMIN` instead, which is what the mount itself needs. Without tracefs Bazzite's graphics card manager
    (`cardwired.service`) ended at every try and was started again every few seconds. This gives root nothing: only root can enter the
    folder, root could mount it by itself, and lockdown closes tracefs at `confidentiality` only, as before D-129. TGOS's checks read nothing from it.
  - The real root's `tgos-protected-hardening.service` finds the capability gone and records "not needed (already
    dropped)". Its self-test, its sysctl and its result file are unchanged.
  - The remote residual of R2 closes when K-11 counts.
- **As built:** both scripts read each `/proc` status file whole and then take it apart (E-370, [KI-153](known-issues.md)).
  Read line by line, bash seeks back after each line, the kernel writes the file anew, and a line that changed length
  in between tore the capability lines: about 1 good start in 22 was measured as `rawio-holder` in the lab (VIRTUAL).
- **Evidence:** E-264, [tests/test_pin_initrd_scripts.py](../tests/test_pin_initrd_scripts.py),
  [record](../evidence/fixes/initrd-rawio-lock/README.md), E-370 ([record](../evidence/fixes/status-torn-reads/README.md)).

### D-130

**A kernel panic restarts the PC until the start has passed its health check (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_panic_restart.py`, E-265). VIRTUAL: in a lab VM on `cb3eb86`
  ([records](../evidence/fixes/panic-restart/vm-e265/README.md)) four panics each restarted after 30 s, `kernel.panic` was
  30 before greenboot's check and 0 after it passed, and `panic=5` was left alone. Not shown: the end unit after a
  failed check, the previous version after the count. Not on a PC.
- **Context:** GRUB counts every start, and after four counted starts that do not pass greenboot's check it starts the
  previous version ([D-135](#d-135)). A count goes on only when the PC starts again. A start that ends in a kernel panic
  stays on the panic: the kernel's default `kernel.panic` is 0, which means "wait for ever", and neither the base nor
  TGOS sets another value (E-265, read from the published 0.1.8 image). The release review of PR 178 found such a
  case. The system's init opens, but an object behind one of its libraries is missing (Linux 7.3.6's overlayfs answers
  `ENOENT`, [KI-152](known-issues.md)). The new PID 1 then ends at once, and the kernel panics ("Attempted to kill init!").
  The initramfs's `CrashAction=reboot` ([D-115](#d-115)) does not cover this, because the initramfs's systemd has
  already handed PID 1 over. A new kernel that panics in a driver, before the check, stops the PC the same way.
- **Decision:**
  - The initrd module `99tgos-pin` gets `tgos-panic-restart.service`. It runs on every start, General or protected,
    because GRUB counts both. It runs before `systemd-modules-load`, dracut's pre-udev hook and udev, which load the
    drivers.
  - Where `kernel.panic` is 0, it sets it to 30 and notes that in `/run/tgos-panic-restart`. `/run` goes along into the
    real root. A panic from then on restarts the PC after 30 s. That is long enough to scan the kernel's panic screen
    with a phone, because nothing keeps the panic's text after the restart (release review). Four counted
    starts then take about two minutes longer than with systemd's 10 s.
  - A value set before TGOS is left as it is. That covers `panic=`, the kernel's `sysctl.kernel.panic=` on the command
    line (the unit's conditions, even when the value is 0) and a kernel built with another default.
  - In the real root, `tgos-panic-restart-end.service` sits in `greenboot-success.target.wants`, with `Requisite=` and
    `After=` on that target. greenboot 0.16.7 reaches that target only when its check passed. The check is `RequiredBy=`
    the target and ordered before it; the stored units are in
    [evidence/fixes/boot-counting/sources](../evidence/fixes/boot-counting/sources/).
  - Where `kernel.panic` still has the noted value, the end unit sets it to 0 and then applies the system's own sysctl.d
    setting again (`systemd-sysctl --prefix=kernel.panic`). A value that something else set since is left alone.
- **Why:**
  - A panic before the check is a start that failed, and only a restart lets the count end it.
  - After a passed check, a panic is there for the person at the PC to read. Bazzite's default stops on it, and its `ujust` ramoops recipe
    (which keeps the message in pstore) sets `kernel.panic = 5` only when the person at the PC asks for it.
  - The initramfs is TGOS's own on every start (K-10 identifies it). Nothing in the real root's `/etc` has to be right
    for the restart to work.
- **Rejected alternatives:**
  1. `panic=30` on the kernel command line. It would also cover a panic before the initramfs's systemd starts. But it is a
     word that K-6 reads on protected entries; a `kargs.d` change reaches PCs with layered packages only through
     `tgos-update-kargs` ([KI-08](known-issues.md)); and it holds for the whole session.
  2. `kernel.panic` for the whole session, without the end unit. A panic in a game would restart the PC after 30 s and
     take its message with it, unlike Bazzite. ([D-250](#d-250) keeps the message, so this reason fell. Until the check nothing changed.)
  3. `CrashAction=reboot` in the real root as well. A crash of the system's PID 1 during a game would restart the PC.
  4. Checking every library of the system's init in the initramfs, as for the init itself (KI-152). The list is a dozen
     libraries that changes with systemd, and it would cover no other panic.
- **Consequences:**
  - Until the check passes, a panic in the initramfs or the real root restarts the PC after 30 s, and the start is counted.
    The kernel draws its panic screen first (`CONFIG_DRM_PANIC`, a QR code, in the published 0.1.8 kernel), so it shows for
    those 30 s.
  - A panic before the initramfs's systemd starts (the kernel's own start, a built-in driver) still stops the PC.
  - Where the end unit never runs, a panic restarts the PC for the whole session. That is a PC whose greenboot check
    fails or never runs (greenboot masked), or one whose `/run` note was changed by hand (the unit fails and says so).
  - A `kernel.panic` line in the real root's sysctl.d wins from `systemd-sysctl.service` at sysinit on. With 0 there, the
    restarts end before the check: that is the person's own setting.
  - Where kdump has a crash kernel loaded (General mode only; Protected Gaming Mode forbids kexec), the crash kernel runs
    first.
  - The SATA health reading in the initramfs ([D-129](#d-129)'s consequence) now asks `smartctl -n standby`. A disk that
    the firmware left asleep is not woken. Waking can take longer than its 8 s limit, and a `smartctl` killed while waiting
    in the kernel would still hold `CAP_SYS_RAWIO` when the deployment is measured. Such a disk answers exit status 2 at
    once and reads "unknown ... or found it asleep" for this start (release review of PR 178).
- **Evidence:** E-265, [tests/test_panic_restart.py](../tests/test_panic_restart.py),
  [record](../evidence/fixes/panic-restart/README.md).

### D-131

**A relying party can set a release floor for the kernel and the initrd (2026-12-16)**

- **Status:** accepted. UNIT (`tests/test_verify_result_release.py`, E-266), also on the real verifier's signed results for
  the genuine 0.1.8 boot vectors (a simulated TPM, VIRTUAL vectors; that entry names one release). The published list's
  entry that 0.1.6 and 0.1.7 shared is tested with its names.
- **Context:** K-10 accepts the kernel and the initrd of every published TGOS release that is not withdrawn
  ([D-106](#d-106)). So a PC started from an older release passes, also after a newer release fixed a hole in that kernel.
  That covers a rollback to an old signed TGOS ([threat-model.md](threat-model.md), "an OLD signed TGOS is given to PCs")
  and a known-bad signed kernel (BYOVK). An entry's `withdrawn` field refuses it, but only in verifiers that have updated
  their list, and none is withdrawn yet. K-10's signed evidence already names the matched entry's releases
  (`matched.releases`).
- **Decision:** `tgos verify-result --require-min-release VERSION` needs these, and is exit 1 otherwise:
  - K-10 is in the result exactly once, with the status `pass`, on a basis the TPM binds (as `--require-pass`,
    [D-128](#d-128)).
  - At least one name in `matched.releases` is VERSION or later. Names are `N.N.N` with ASCII digits, at most four per part
    and no leading zeros, and are compared as numbers (0.1.10 is later than 0.1.9). Any other name (a local build, `dev`,
    a typo) counts for nothing.
  - A VERSION that is not such a name is exit 2.
  - The floor is read only after the pinned key, the signature and the lifetime.
  - Like `--require-pass`, it does not ask for the TPM, and the output says so without `--require-met`.
- **Why:** the relying party knows which releases it trusts, and the verifier's list knows which files each release
  shipped. The floor needs no new verifier, no new field and no update of anybody's list. An entry counts by its latest
  release, because K-10 proves files, not a version. A kernel and initrd that 0.1.8 and 0.1.9 both shipped are 0.1.9's
  files, and refusing them would refuse 0.1.9 itself.
- **Rejected alternatives:**
  1. A floor in the verifier (`tgos verifier --min-release`), so that K-10 fails. The signed verdict would then depend on
     a setting of the verifier's operator, and two relying parties of one verifier could not differ.
  2. The deployment's release (K-11) as well. K-11 is shown and not counted ([D-121](#d-121)), and no published release
     passes it. A floor for it belongs with the decision to count K-11.
  3. Comparing release names as text. "0.1.10" sorts before "0.1.9".
- **Consequences:**
  - The floor says which files started the PC, not which TGOS runs on it. Files that an older release shares with VERSION
    pass. The system's files are K-11's.
  - The floor is only as right as the verifier's `data/reference/boot-files.json`. A list without the newer release
    refuses a good PC (closed). A `releases` list that wrongly names a newer release would admit an old kernel, and the
    signature does not make the list right. The release steps add a release's name with `tools/bootfiles.py add
    --release`, from the files of the release's own build ([build-and-test.md](build-and-test.md#publishing-a-version)).
  - Exit 1 now also means "a floor not met" ([attestation-protocol.md](attestation-protocol.md)).
- **Evidence:** E-266, [tests/test_verify_result_release.py](../tests/test_verify_result_release.py),
  [record](../evidence/fixes/require-min-release/README.md).

### D-132

**A kernel's config file is taken only when it is the config the kernel carries inside (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_kernel_embedded_config.py`, E-371). Both published 0.1.8 images were read from
  the registry with `tools/bootfiles.py`'s own reader: their kernel (7.3.6-ogc4.1) carries its config file byte for byte,
  through Python's zstd module and through the `zstd` program ([record](../evidence/fixes/kernel-embedded-config/README.md)).
  No image build has run the gate yet; the pull request's two image builds are its first run.
- **Context:** D-125 and D-126 judge a kernel by `usr/lib/modules/<version>/config`, the kernel package's record of its
  build. Nothing tied that file to `vmlinuz` (E-254's review RG-3): a package, a base or a layer could ship a file that
  passes beside a kernel built otherwise, and K-10's D-125 rule and the checks D-126 gates would then rest on another
  kernel's options. TGOS's kernels are built with `CONFIG_IKCONFIG=y`, which puts the build's config, gzip-compressed,
  between the markers `IKCFG_ST` and `IKCFG_ED` inside the kernel.
- **Decision:** `embedded_kernel_config()` in `src/tgos/policy/bootfiles.py` reads that config out of `vmlinuz`, and the
  file is taken only when it is the same bytes. `CONFIG_IKCONFIG=y` joins `KERNEL_CONFIG_REQUIRED`. The image build
  (`check_image_root`, build step 8b) and both readers of `tools/bootfiles.py` (`--root`, `--registry`) compare; in a
  registry image the kernel the image ends up with is compared (a TGOS layer may replace it). The reader follows the
  x86 boot protocol and the kernel's own decompressor: the setup header names the compressed kernel, which must be one
  gzip, xz or zstd stream (the first zstd frame, as the kernel reads only that one), followed by nothing (gzip) or by
  the kernel's size (xz, zstd), and must unpack to that size; the config blob must be one gzip stream. Every read is
  bounded (512 MiB for the kernel, 4 MiB for the config, 256 MiB of xz memory, 120 s for the `zstd` program). Anything
  else is a named problem, never a pass.
- **Why:** the comparison turns the file from the package's word into a statement about the kernel that is published
  beside it, at the cost of unpacking about 78 MiB once per kernel (under a second for 0.1.8). The file stays the
  thing that is judged, so the rules, their messages and their tests do not change.
- **Rejected alternatives:**
  1. Judging only the config inside the kernel and dropping the file: it gives the same result for an honest kernel,
     but a kernel whose package ships a different file would then go unnoticed, and the file is what people and other
     tools read.
  2. Comparing only the options the rules read: equality is simpler, and a difference anywhere means the file is not
     this kernel's record.
  3. Keeping the `zstd` program out and requiring Python's zstd module: the image build is meant to use Python 3.14's
     module, as E-268's initramfs check does, but a checkout with Python 3.13 and no `backports.zstd` would then not run
     `tools/bootfiles.py` at all. The program is given the first frame alone, so both ways read the same bytes (review
     RE371-2).
- **Consequences:** a base whose kernel is built without `CONFIG_IKCONFIG=y` (or with it as a module) stops the image
  build and cannot be published until the decision is changed. The image build needs Python's zstd module or the
  `zstd` program. What is read is the payload that the setup header names; the boot code finds its kernel by its own
  link-time addresses, so a `vmlinuz` crafted to name another payload is not caught by this rule. The kernel's digest
  in `boot-files.json` (K-10) pins the file itself.
- **Evidence:** E-371, [tests/test_kernel_embedded_config.py](../tests/test_kernel_embedded_config.py),
  [record](../evidence/fixes/kernel-embedded-config/README.md).

### D-133

**A verifier check names every kernel module that a protected boot read for loading that is not one of a TGOS release's own (2026-12-22)**

- **Status:** parts 1 and 2 accepted and built as check K-12 (E-374, UNIT): the list `data/reference/kernel-modules.json`
  (7.3.6, read from both published 0.1.8 images) and the check, shown and not counted. Part 3 (`ima_policy=critical_data`
  on the protected entry) is built on `dev` too (E-375, UNIT; in a lab VM, below). On the recorded 0.1.8 protected boot (VIRTUAL lab VM) K-12 says `warn`: all
  102 module entries are listed, and that start did not record modules loaded from memory. In a lab VM with part 3 (VIRTUAL,
  `c49ddf4`, one run, [records](../evidence/ima-modules/vm/README.md)) K-12 passed on a protected start, after `modprobe` and after an `init_module()` load of a
  listed module; its `fail` on an unlisted module rests on the unit tests (`tests/test_kernel_modules.py::test_k12_fails_on_an_unlisted_module_and_the_verdict_does_not_change`) **[UNTESTED]** in a VM. Not run on a PC. The
  feasibility note is E-373 ([research](../research/ima-module-attestation.md)): on the four recorded TGOS boots the IMA
  list held only module reads, and each one matched a module file of the published image with the same kernel, and none
  of the other kernel's (UNIT, [record](../evidence/ima-modules/README.md)).
- **Context:** EAC-1 asks that every loaded module be signed by a trusted key. K-2 shows the signature policy, and the
  MOK list is shown, but no check said which modules ran: a module signed by an enrolled key, or an older module of the
  same key with a known flaw, passes the policy (TGOS-IMA-1, WIN-17; rank 4 of the
  [trust-gap list](anti-cheat-trust-gap.md)). Under Secure Boot the kernel's IMA architecture policy already records
  every module file read for loading in PCR 10 (path and SHA-256 of the file as read), and the verifier binds that list
  to the quote, but read only its first entry, `boot_aggregate` ([D-007](#d-007)).
- **Decision:**
  1. A reference list per kernel build: the SHA-256 of every module file of each published TGOS image with that kernel,
     and for compressed files also of the unpacked module (what an `init_module()` buffer carries). `tools/kernelmodules.py`
     makes it from a registry image (streamed, every layer checked against its digest) or a mounted build, as
     `tools/bootfiles.py` makes the boot-file list. The images and releases of one kernel share one list: a start of
     `tgos` passes with a module only `tgos-nvidia` holds. A withdrawal in any list wins.
  2. Check K-12, shown and not counted (as K-11, [D-121](#d-121)), judges the TPM-bound part of the IMA list on a
     protected boot whose kernel K-10 matched, and only with an intact `boot_aggregate` seal. Each entry is judged by its
     template and digest, never by its name: a file entry must be a listed module file, an `init_module` buffer must
     hold the digest of a listed module as the kernel received it. `fail` when an unlisted entry comes before anything
     that leaves the result open, when entry 1 names another kernel, or when the kernel's list is withdrawn. `unknown`
     when the measured command line carries an IMA word other than `ima_policy=critical_data` (`ima_policy`, `ima_tcb`
     and every word it starts, `ima_template`, `ima_template_fmt`, `ima_hash`, `ima`), after a loaded policy
     (`ima_policy_loaded`), a violation, an entry in another PCR or a digest that is not SHA-256: from there on a file
     entry need not be a module (review RK12-1). `pass` only when every entry is listed and entry 1 is the kernel's own
     `kernel_version` record, which ima_init writes only with a critical-data rule; otherwise `warn`. A result names at
     most 20 entries, each by its file name only (RK12-2, RK12-7).
  3. The protected entry carries `ima_policy=critical_data` (`data/protected-kargs.conf`, E-375), so `init_module()`
     buffers are recorded too, and K-12 can say `pass`. It adds one CRITICAL_DATA rule and keeps the Secure Boot rules.
     K-12 judges nothing when the firmware did not measure Secure Boot as on, and says `unknown` when IMA recorded no
     module file: without the architecture policy (Secure Boot off, or shim's validation off, which the kernel reads as
     off) only critical data is recorded, and that list would otherwise pass (review RV75-1). A written IMA policy
     (`ima_policy_written`) and a kexec record (`kexec_load`, `kexec_execute`) also leave the result open.
- **Why:** the list already exists on every TGOS protected boot, and a digest names the module's exact bytes, which a
  signature does not. Being shown first keeps a missed case from turning a good PC's verdict into `not_met`. Root on the
  PC can extend PCR 10 after the kernel's entries, never remove or reorder them: what root appends can turn `fail` into
  `unknown`, never into `pass` or `warn`.
- **Rejected alternatives:**
  1. Blocking `init_module()` instead of measuring it: LoadPin would, but the kernel is built without it; IPE could, but
     its policy must be signed by a key in the secondary or platform keyring, which TGOS does not hold.
  2. The `ima-modsig` template with a signature check: it proves who signed a module, not which module, and it changes
     the template the seal reads.
  3. A module list inside the image as the only list: the system being judged cannot vouch for itself. The list does
     travel in the image, as every list in `data/reference/` does, for `tgos status`; a verifier uses its own copy.
  4. Reading the measured command line for `ima_policy=critical_data` as the sign that `init_module()` is recorded: entry
     1 shows the rule the kernel actually used; the command line is still read for words that change the policy.
- **Consequences:** a new kernel in the base needs a new list (602 KB with paths for 0.1.8's two images), made before the
  release build like the boot-file entries ([build-and-test.md](build-and-test.md#publishing-a-version)). Without one,
  K-12 says `unknown`. What K-12 cannot see: modules loaded before IMA starts (a `request_module()` between the
  initramfs unpacking and IMA's late start; whether TGOS's kernel does that is not known **[UNTESTED]**), loads after
  the quote, whether an entry was loaded or refused, and loads after a signed IMA policy replaced the kernel's rules
  without recording itself. Whether TGOS's own initramfs (D-115) keeps module files byte for byte is not shown: the
  recorded boots used the base's initramfs. Lab case G ran on a build with TGOS's own initramfs, and every module file in IMA's
  list was a listed one (VIRTUAL); which of them the initramfs loaded was not recorded.
  With part 3 the kernel also records SELinux's state and each device-mapper mapping's name and UUID (an encrypted
  volume's LUKS UUID, LVM names that somebody chose, disks unlocked later) in plain text, and `tgos attest` sends them with
  the IMA list: no key material, and the EK and `root=UUID=` already identify the PC to a verifier
  ([threat model §4.7](threat-model.md#47-privacy-a6)). An IMA list from a real PC with the word must be read for these
  before it is committed under `evidence/`.
- **Evidence:** E-373, E-374, [research](../research/ima-module-attestation.md), [record](../evidence/ima-modules/README.md),
  [E-374 record](../evidence/ima-modules/e374/README.md), [E-375 record](../evidence/ima-modules/e375/README.md).

### D-134

**A release can withdraw one of its own kernel modules, and K-12 then names it where a protected start read it (2026-12-22)**

- **Status:** accepted and built (E-376, UNIT). One module is withdrawn since E-478: `tls.ko` of 7.3.6 ([D-220](#d-220)). K-12 stays shown and not counted ([D-133](#d-133)).
  Lab case G ran K-12 with this reader and no withdrawal (VIRTUAL, [records](../evidence/ima-modules/vm/README.md)); a withdrawn module was not tried in a VM
  **[UNTESTED]**.
- **Context:** BattlEye refuses software that uses known-vulnerable, validly signed kernel drivers (`BE-3`), and Windows has
  Microsoft's driver blocklist (`WIN-6`). TGOS had nothing of the kind for Linux modules (`TGOS-REV-1`). K-12 accepted
  every module that a release published for its kernel, so a module of the release with a flaw found later passed. A list
  could only be withdrawn for a whole kernel.
- **Decision:**
  - A kernel's entry in `data/reference/kernel-modules.json` may carry `withdrawn_modules`, a map from the SHA-256 of a
    module's file, and of a compressed module's contents, to the reason, for example the flaw's CVE.
    `tools/kernelmodules.py withdraw --kernel K --module PATH --reason TEXT` writes every digest that the entry gives the
    path (as the entry names it, under `/usr/lib/modules/<kernel>/`). The tool refuses a path the list does not name, a
    reason it cannot show (not printable ASCII, empty, over 300 characters), and a second withdrawal. `verify` refuses a
    withdrawn digest that is no module of the entry. `add` says so when it lists a new build of a withdrawn module.
  - The module stays listed. An entry with its file's digest, or with its contents in an `init_module` record, is
    named as withdrawn, with its path and the reason, and not as unknown. One withdrawal covers a compressed module
    loaded from its file and from memory.
  - A withdrawal in any list wins. The union of the verifier's own list and every installed deployment's list keeps
    it, even where another list names the same bytes without it, or under another path.
  - An entry with a key the reader does not know (a misspelled `withdrawn_module`, say) is unreadable, so K-12 judges
    nothing, and the tool refuses to rewrite the file.
  - A withdrawn module fails K-12 under the rule for an unknown module (review RK12-1): firm only before anything
    leaves the result open, and never with an IMA word on the measured line. After such an entry it is named, and the
    result is `unknown`.
  - A relying party that wants a withdrawn module to refuse the PC can ask for it with
    `tgos verify-result --require-pass K-12` ([D-128](#d-128)). Whether a vendor uses it is the vendor's choice.
- **Rejected alternatives and why:**
  1. Delete the module from the list. The union would bring it back from an older deployment's list. An entry would
     read as a module TGOS never published, and give no reason.
  2. Key the withdrawal by path. A path names both digests of a module, but also a fixed build of it that a later
     release lists for the same kernel (an out-of-tree module can be rebuilt without a new kernel), which would then
     fail. Another list could also name the withdrawn bytes under another path and take the withdrawal back (review
     RW76-1, RW76-2).
  3. Make the kernel refuse the module. Linux v7.3 checks a module's signature against blocked certificates only
     (`crypto/asymmetric_keys/pkcs7_verify.c`), never against blocked file hashes. IMA checks the hash blocklist
     (`ima_check_blacklist`) only in an appraisal rule for modules. Fedora's kernel signs modules (`CONFIG_MODULE_SIG`),
     so the architecture policy adds no such rule. `ima_policy=secure_boot` adds one, but checks each module against
     the `.ima` keyring, which does not hold the key that signs Fedora's modules: every module would be refused. The
     blocklist is filled from dbx, MOK's deny list and the kernel's build. User space can add to it only with a
     signature of a key built into the kernel, which is Fedora's.
  4. A BPF LSM program that hashes each module (`bpf_ima_file_hash`) and refuses withdrawn ones. It is possible, but
     TGOS has no BPF LSM program of its own yet (`TGOS-BPF-1`). It is a candidate for later.
  5. A `modprobe.d` rule. It works in user space, so root can go around it, and it proves nothing to a verifier. A
     release may still add one beside the withdrawal.
  6. `module_blacklist=` on the protected entry's command line. The kernel refuses a module of that name
     (`kernel/module/main.c`, `early_mod_check`), but after reading the file, which IMA has then recorded, so K-12 still
     sees it. It goes by name, so it also refuses a fixed build, and each withdrawal would change the measured command
     line. A release may add it beside a withdrawal where the module is not needed.
- **Consequences:**
  - A withdrawal reaches a remote verifier when that verifier's list is updated. A PC's own `tgos status` learns of it
    with the next update, whose list is an installed deployment's list.
  - Only a protected start that recorded the module can show it: a module loaded before IMA started leaves no entry
    (D-133).
  - A module withdrawn for a kernel says nothing about another kernel's build of it, nor about a later build for the
    same kernel. Each needs its own withdrawal.
- **Evidence:** E-376, [record](../evidence/ima-modules/e376/README.md), `tests/test_module_withdrawal.py`; the Linux v7.3
  source lines in the record.

### D-140

**A release meets D-135's condition in two steps: in the lab before the tag, and on the development PC before `stable` moves**

- **Status:** accepted. First used for 0.1.9: step 1 VIRTUAL (E-286), step 2 PHYSICAL (E-492).
- **Decided:** 2026-12-22. Tagging and moving `stable` still wait
  for the maintainer's word, because moving `stable` reaches
  every installed PC.
- **Context:** [D-135](#d-135) says that a counted protected start must still give K-10's PASS and the verdict `met` before a release
  carries the counting, because from then on every protected start is a counted one. Its lab case gave K-10's pass and
  `met_on_virtual_tpm` on a counted start (E-273 step 1, VIRTUAL, [records](../evidence/fixes/count-next-starts/vm-e273/README.md)).
  A VM can never give `met`: a virtual TPM is refused by design (KI-42). That build also had 0.1.8's kernel and initrd, so K-10
  matched 0.1.8's list; 0.1.9 has TGOS's own initrd ([D-115](#d-115)). [D-176](#d-176) and PR 228 changed the counting and the
  commands that GRUB measures since.
- **Decision:**
  1. **Before the tag**, in the release run: step 1 of the counting case
     ([lab case](../evidence/fixes/count-next-starts/README.md#lab-case-for-the-release-work-e-273-lab-virtual)) on the release
     build. The start must be counted (grubenv and PCR 8's log show the count), and `tgos attest` must give K-10's pass and
     `met_on_virtual_tpm`. Its records go with the release run's.
  2. **Before `stable` moves**, at step 5 of [Publishing a version](build-and-test.md#publishing-a-version): the development PC runs
     the published version, and on a counted protected start (any protected start after one whose check passed, D-176) `tgos attest`
     gives K-10's pass and `met` (PHYSICAL). Only the maintainer restarts the PC.
  3. If either fails, `stable` does not move. A failure in step 2 after the tag needs a new version, because a tag is not moved
     (Publishing a version, step 3).
- **Rejected alternatives and why:**
  1. Treat `met_on_virtual_tpm` in the lab as enough. The TPM, the firmware's log and the firmware's PCR 8 lines of a real PC are
     not in a VM, and D-135 asks for `met`.
  2. Move `stable` first and check on the PC with the daily update. Every installed PC would then get the version before the check.
  3. Wait with the tag until the PC has checked a lab build. A lab build is not the published image; the PC would have to run an
     image that no PC is meant to keep, and the check would have to be done again on the release.
- **Consequences:**
  - A release takes one restart of the development PC by the maintainer between the tag and the move of `stable`.
  - The PC is checked with its own state, for example its added packages. On such a PC `bootc switch` drops the added packages (E-203, VIRTUAL; corrected on 2026-12-22, this record said
    that it refuses, but that is `bootc upgrade`, KI-08), and the daily update still follows `stable`, which gives the older version until step 6. There the switch is
    `sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/OWNER/tgos:VERSION`, and after step 6 the same command with
    `stable` puts the PC back on the published address, which then names the same image (PHYSICAL on 2026-12-23 with 0.1.10,
    [output](../evidence/M5/0.1.10/real-pc/back-to-stable.txt): the same image, packages and parameters were loaded; the restart into it is not seen yet).
  - Until step 2 had passed once, D-135's `met` was **[UNTESTED]** on a PC. It passed on 2026-12-22 (E-492).
- **Evidence:** step 1: E-286 ([judged results](../evidence/M5/0.1.9/judged-stages.txt)). Step 2: E-492 ([record](../evidence/M5/0.1.9/real-pc/README.md)). The PC was
  loaded with the `rpm-ostree rebase` above; it does not bring a new version's kernel parameters (KI-08), so 0.1.9's two new ones
  were added with `rpm-ostree kargs`. The way back to `stable` is not in that record.

### D-145

**On mains power the PC's analog sound chip stays awake, through a script that Bazzite's own TuneD profiles include (2026-12-22)**

- **Status:** accepted. UNIT, and the base's own TuneD and tuned-ppd ran with the files on a made-up `/sys` in a cloud container (E-290). Not run on a PC: **[UNTESTED]**.
- **Context:** the kernel powers an HD-audio chip down after 1 second without sound (the base's kernel configuration), TuneD's `balanced` profile sets 10 seconds, and the kernel's documentation says that a click or pop may be heard at each change.
  People report it for TuneD's profiles behind "Balanced" and "Power Saver" ([linux-annoyances.md, item 18](linux-annoyances.md#18-a-pop-when-sound-starts-after-a-pause)). TuneD writes its value whenever a profile starts, so a setting made once at the
  start of the PC does not last.
- **Decision:** the build adds `tgos-sound-awake` to the `include` of Bazzite's `balanced-bazzite` and `throughput-performance-bazzite`, the profiles behind "Balanced" and "Performance" (`image/build/sound-profiles.py`). Its script does nothing on
  battery (`systemd-ac-power`). On mains power it writes `on` to `power/control` of every chip `hdaudioC*` that has a `snd_hda_codec_*` driver, is no HDMI chip and is on `auto`. It notes these chips and puts only them back when the profile ends.
  The build stops if the base maps the two settings to other profiles or builds these two another way.
- **Rejected alternatives:**
  1. TGOS's own profiles `tgos-balanced` and `tgos-performance`, chosen in `/etc/tuned/ppd.conf`. This was the first version. TuneD saves the running profile's name in `/etc/tuned/active_profile`, and a PC takes that file along to another image. On
     stock Bazzite or an older TGOS the name does not exist: TuneD then applied no profile at any start, while the desktop showed its power setting as normal. The independent review found it and ran it with the base's TuneD.
  2. TuneD's own option, `[audio] timeout=0`. It sets the module's parameter for every card. The HDMI chip of a graphics card would then stay awake too, except on cards that the kernel handles through vga_switcheroo, and the kernel ties the card's
     power to it (`quirk_gpu_hda`, a device link). That could keep some desktop graphics cards powered while the monitor sleeps, which is the open question [KI-81](known-issues.md) and not to be settled by a sound fix.
  3. A `modprobe.d` file or `snd_hda_intel.power_save=0` on the kernel's command line. TuneD overwrites the parameter when its profile starts, and the parameter has the fault of alternative 2.
  4. `/etc/tuned/post_loaded_profile`, TuneD's own way to add a profile on top of every other. It would also act in "Power Saver", and it is one file of the PC's in `/etc`, which an owner may use for something else.
  5. A udev rule that writes `on` when the chip appears. It does not know about batteries, and it would never give the chip back in "Power Saver".
  6. An opt-in tweak, as [D-050](#d-050) made for WirePlumber's sleep (`sound-idle`). That tweak keeps every sound device busy. This change touches the analog chips only and only on mains power, and a person who hears the pops does not know
     the cause.
- **Consequences:**
  - The chip draws power on mains power all the time. How much was not measured. It is not a change to make games faster, so [D-054](#d-054)'s rule does not ask for a measurement, and no gain in speed is claimed.
  - The gaps are in [KI-170](known-issues.md): "Power Saver", other kinds of sound chips, "Performance" on a PC that is unplugged or plugged in later, a chip that appears late.
  - Nothing in `/etc` changes. A `ppd.conf` or a TuneD profile that somebody made keeps working; the fix is there whenever one of the two profiles runs, also when it was chosen with `tuned-adm`.
  - TGOS never gives TuneD a profile name of its own that the desktop could choose ([tests/test_everyday_sound.py](../tests/test_everyday_sound.py) checks it).
  - *Later (E-500):* the base of 0.1.10 keeps the HDMI and DisplayPort outputs awake by a rule for WirePlumber. This decision still leaves their chips alone; that rule stays as Bazzite has it ([D-232](#d-232)).
- **Evidence:** E-290, [tests/test_everyday_sound.py](../tests/test_everyday_sound.py), [record](../evidence/fixes/everyday-sound/README.md) with the [review](../evidence/fixes/everyday-sound/review.md).

### D-146

**A PlayStation controller's sound devices get the lowest priority and stay usable (2026-12-22)**

- **Status:** accepted. UNIT, and the base's own WirePlumber and PipeWire ran with the file and made-up devices in a cloud container (E-290). Not run on a PC or with a controller: **[UNTESTED]**.
- **Context:** a DualSense or DualShock 4 on a USB cable is also a USB sound card, and WirePlumber prefers USB sound devices to the mainboard and the monitor. A person who never chose an output gets the game's sound on the controller, and voice chat gets
  its microphone ([linux-annoyances.md, item 17](linux-annoyances.md#17-a-playstation-controller-that-takes-over-the-sound)).
- **Decision:** a file in `/usr/share/wireplumber/wireplumber.conf.d` sets `priority.session` and `priority.driver` of these devices to 100, below every value that WirePlumber gives to other hardware. The base's ALSA profile splits a DualSense into
  several devices on top of a hidden one (`alsa_output.hw_...`). The rule reaches the visible ones, which are those that can become the default; the hidden one keeps its `priority.driver`.
- **Rejected alternatives:**
  1. Switch the devices off (`node.disabled` or `device.disabled`), as guides do. A headset in the controller's socket would then not work, and games that play haptics through the controller's sound device would lose them.
  2. Match every USB device whose name has "Controller". Other makers' controllers with a headset socket carry the person's headset (an Xbox controller, for example). No report of the same trouble with them was found.
  3. Raise the mainboard's and the monitor's priority. That would also put them above a USB headset, which people expect to take over.
- **Consequences:** a person who wants the sound on the controller chooses it once in the sound settings, and WirePlumber keeps that. A choice that was stored before the update stays, so a PC on which the controller was once chosen is not changed.
- **Evidence:** E-290, [tests/test_everyday_sound.py](../tests/test_everyday_sound.py), [record](../evidence/fixes/everyday-sound/README.md).

### D-147

**Mouse acceleration and push-to-talk outside the window are explained, not changed (2026-12-22)**

- **Status:** accepted. The names, the defaults and KDE's warnings were read in the base's Plasma 6.8.4 (E-291). Nobody has used the switches on a TGOS: **[UNTESTED]**.
- **Context:** people who come from Windows ask why the mouse speeds up when it is moved fast, and why push-to-talk does not work, or takes its key away from the game. The first is a KDE default with a switch in System Settings. The second depends
  on the voice program: one that runs on Wayland, as Discord does now, asks KDE for a global shortcut, and one that runs as an X11 program gets what KDE's page "Legacy X11 App Support" allows ([linux-annoyances.md](linux-annoyances.md#settings-that-kde-already-has)).
- **Decision:** TGOS keeps KDE's defaults and adds no `ujust tgos-tweaks` entry. The annoyances page names the switches, what they cost, and the choice of key that needs no change (for a Wayland program a key that the game does not use, for an X11
  program Ctrl, Alt or Shift).
- **Rejected alternatives:**
  1. A default of no acceleration in the image. KWin reads a default for mice alone (`[Libinput][Defaults][Pointer]` in `kcminputrc`, `src/backends/libinput/connection.cpp` of 6.8.4), so it could be done. But it is a matter of taste, many people are used to
     the acceleration, and TGOS changes a default only where something is broken.
  2. An opt-in tweak for either, as [D-050](#d-050) made three. Those are files of their own that one command puts there and takes away. These settings live in KDE's shared files (`kcminputrc`, `kwinrc`), which System Settings writes too, so the
     tweak would have to edit a file that is not TGOS's and could not take back exactly what it did.
  3. Taking the KDE change that lets a push-to-talk key reach the game too. There is none to take: by KDE's forum it is planned and needs a change in Discord as well.
  4. Letting X11 programs hear all keys or the mouse buttons by default. KDE's own text says that listening to all keys can let malicious software steal passwords, and calls the mouse buttons "Moderate security". A system that is about trust does not
     loosen that for everybody.
- **Consequences:** a person has to find the page or the switch. If many ask, the login notice or the dashboard could link to it.
- **Evidence:** E-291, [record](../evidence/fixes/everyday-on-the-base/README.md).

### D-150

**A title that an anti-cheat opens only for Valve's SteamOS stays pending, is named as such, and TGOS never says it is SteamOS to get in**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-22 (E-300, E-301).
- **Context:** Anti-Cheat Expert (ACE) lets some titles run on a Steam Deck or SteamOS and refuses other Linux systems. For three
  titles GamingOnLinux saw both in its own tests (Mecha BREAK, Infinity Nikki, Wuthering Waves). For a fourth, NTE: Neverness to Everness, it saw
  the refusal on desktop Linux; that the game runs on SteamOS is Valve's rating only. Valve rates such a title Playable on SteamOS, so by
  Valve's rating alone it would look open for TGOS. Players get past the refusal with a variable that tells the game it runs on SteamOS, or with a modified Proton that sets it.
- **Decision:**
  1. Such a title is `pending_publisher_authorization`, with a requirement profile (a Linux path exists) and the new field
     `steamos_only`: what was seen, by whom, when, and the source. The status's definition says so.
  2. The matrix lists these titles in a section of their own. `tgos games` and the dashboard say "SteamOS only".
  3. TGOS is not SteamOS. No variable, launch option or Proton build that claims SteamOS or a Steam Deck is set, shipped or
     recommended by TGOS (CONTRIBUTING.md, rule 1: never deceive an anti-cheat). The list says that such settings exist where they are the
     reason for a status, because the trackers count them as "works". It never spells one out. A test searches the advice, the fields
     `blocker` and `seen`, and the matrix without its addresses for the known settings. A cited page may contain one (Wuthering Waves).
- **Rejected alternatives and why:** (1) `platform_requirements_satisfied` because Valve rates it Playable: the anti-cheat refuses this very
  platform. (2) `blocked_proprietary_os_dependency`: the anti-cheat's Linux path exists and works, and the publisher can open it. (3) A sixth
  status: the player's answer ("the publisher has not let this system in") is the pending status's, and every reader of the statuses
  would have to learn a new one. (4) Spelling out the workaround with a warning: it is a false statement about the PC to an anti-cheat, and an
  account may be at risk.
- **Consequences:** The field rests on dated tests of others, not ours, and must be read again when the title is reviewed. What a player sets by
  hand is theirs; TGOS does not look for it.
- **Evidence:** `tests/test_games_library.py` and `bench/tests/test_bench.py` (the `steamos_only` tests),
  [record](../evidence/games-refresh-2026-12-22/README.md#3-only-on-valves-steamos).

### D-151

**An open Linux path needs Valve's newest saved report on SteamOS and a second sign beyond SteamOS; "kernel-level" on a Steam page does not decide; the validator checks what a machine can check**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-22 (E-300, E-301).
- **Context:** The list grew from 53 to 124 titles in one step. With 53, each case was argued by itself, and two arguments did not hold: Throne and
  Liberty was left out because its Steam page says "kernel-level", and Delta Force and MapleStory were `blocked` because their
  anti-cheats were taken for Windows-only while the same anti-cheats ran under Proton in other titles. The field `valve` was typed by hand and could
  differ from the saved report.
- **Decision:** A title may be `platform_requirements_satisfied` when
  1. its anti-cheat is named by its Steam page, its publisher or a named tracker, and the entry says which;
  2. for a title on Steam, Valve's newest saved report rates it Playable or Verified on SteamOS;
  3. something says that the path is not for SteamOS alone: a tracker that lists it as working on Linux, the publisher's own words, or a native Linux
     client.

  Steam's words "kernel-level anti-cheat" describe the Windows component. They stand on the pages of titles whose publishers support
  Linux, so they do not decide. Where the sources contradict each other and dates do not settle it, or only trackers speak, the title is `not_tested`.
  `bench/gen_game_matrix.py` enforces rule 2, and that `valve` says what the newest saved raw report says. Rules 1 and 3 are a person's
  reading, written into the entry.
- **Rejected alternatives and why:** (1) Valve's rating alone: SteamOS-only titles pass it ([D-150](#d-150)), and Valve tests that a game starts and plays on
  its hardware, not every online mode. (2) A tracker alone: AreWeAntiCheatYet has entries years older than the present state (For Honor,
  SCUM). (3) Only titles whose publisher names Linux: most publishers never do, though the path works; the entry
  says when no statement was found. (4) Leaving titles out when unsure: a player who looks for one then learns nothing; `not_tested` with the
  reason says more.
- **Consequences:** "Satisfied" still says only that a path is open and that TGOS meets the requirements it publishes. It promises no match
  on TGOS. A new raw report that turns a rating around makes the unit tests fail until the entry is read again.
  Titles without a Steam app (Rocket League's Epic version, Genshin Impact) have no rule 2, so they need a publisher's statement.
- **Evidence:** `bench/tests/test_bench.py` (`test_every_steam_title_repeats_its_newest_saved_valve_report`, `test_a_rating_that_changed_is_named`,
  `test_the_report_fetched_last_counts_whatever_folder_it_is_in`),
  [record](../evidence/games-refresh-2026-12-22/README.md).

### D-155

**The dashboard's page Updates shows what updates do on this PC and goes back to the version before with a button**

- **Status:** accepted. UNIT (E-310); the window was opened with real GTK and stand-ins for rpm-ostree and pkexec. VIRTUAL: in a lab VM
  ([records](../evidence/fixes/updates-page/vm/README.md)).
- **Context:** going back from a bad update is one command since [D-085](#d-085), but it needs a terminal and somebody who knows
  the command. The dashboard showed nothing about updates ([D-110](#d-110), alternative 2).
- **Decision:**
  - `tgos-failed-updates status --json` gives the facts of `status` ([D-111](#d-111)) and what `back` would do, from the same
    `plan()`. The page works nothing out by itself. The text of `status` is made from the same facts.
  - The button asks a question with both versions, whose safe answer is the default. Then it runs
    `/usr/bin/pkexec /usr/libexec/tgos/tgos-failed-updates back-now DIGEST CHECKSUM`, as the terminal does. The program plans
    again as root and refuses if the versions are not those of the question. *Later: [D-376](#d-376) adds the loaded copy that goes, and the serial of the entry that stays.*
  - The polkit action `org.tgos.updates.back` gives that password window a text in words. It matches only that program with
    `back-now` as its first argument (`exec.argv1`), and needs an administrator's password every time, as before.
  - A restart is offered after its own question, and runs `systemctl reboot` as the user, so logind's locks hold. It is not
    offered while an update runs, or while the running version is the one to keep.
  - The page is read again when it comes into view, on Refresh, after going back, and every 15 s while an update runs.
- **Rejected alternatives and why:**
  1. A polkit action without a password for the active user: going back changes which system starts for everybody
     who uses the PC, and the terminal's way asks for the password too.
  2. The command line in the password window, as the dashboard's other action has it (KI-99): two 64-digit numbers say nothing to
     a person. The action is fixed to one word, so one sentence is true for every call. Every other word of the program keeps
     polkit's own question, which shows the command line.
  3. The dashboard reads rpm-ostree itself: a second copy of the plan could offer what the program refuses.
  4. A button to go forward again, or to change between images: `sudo bootc upgrade` and `ujust tgos-updates` do that, and a
     wrong press there costs a player more than a missing button.
- **Consequences:**
  - After going back, a newer version that the daily update loads before the restart takes the place of the version gone back to
    ([KI-180](known-issues.md)). The page and the question say so. *Later: [D-157](#d-157) keeps that version on the PC too, and the texts say that.*
  - The page's help link names `main`, where the help page is only from the release on that brings it.
  - In a lab VM (VIRTUAL): the page drawn by the image's GTK 4.24.2 and libadwaita 1.10.0, polkit's text in pkexec's text agent, and
    `back-now` as root, which left the same state as `ujust tgos-updates back`. polkit's graphical window, a click on the button and
    anything on a PC are **[UNTESTED]**.
- **Evidence:** E-310; `src/tgos/dashboard/updates.py`, `src/tgos/dashboard/app.py`,
  `image/files/usr/libexec/tgos/tgos-failed-updates`, `image/files/usr/share/polkit-1/actions/org.tgos.updates.policy`,
  `tests/test_dashboard_updates.py`, `tests/test_dashboard_window.py`, [record](../evidence/fixes/updates-page/README.md).

### D-156

**The first healthy start of a newer TGOS version is told in a login notice, and every update notice opens the page Updates**

- **Status:** accepted. UNIT (E-311); VIRTUAL: a real first start after an update in a lab VM
  ([records](../evidence/fixes/updates-page/vm/README.md)). Amends [D-110](#d-110).
- **Context:** the daily update loads a version in the background, and the next restart starts it without a word. A player whose
  game then stops working does not know that anything changed, nor that the version before is still on the PC.
- **Decision:**
  - `tgos-failed-updates record` notes the version of each healthy start that is the boot menu's first entry, in
    `/var/lib/tgos/last-start.json`. If the running TGOS version has a higher number than the noted one, the note for the desktop
    has the kind `updated`, with both versions. Without that file, or if the noted version is no longer on the PC, the boot
    menu's next other version counts as the one before.
  - What greenboot or GRUB did is told first: one notice per start.
  - The notice names both versions, and says that the page Updates tells whether the PC can go back, and does it. It promises no way
    back, because some PCs have none (after a hold, or with one version on the PC).
  - A click on any update notice opens the page Updates (`tgos-dashboard --page updates`), for 30 minutes as D-062's notice.
- **Rejected alternatives and why:**
  1. Release notes in the notice: they would need the network or another file in the image, and the page links to them.
  2. A notice when an update is loaded, before the restart: nothing has changed for the player at that point, and it would come
     again at each login until the restart.
  3. A mark per user, so that a missed login is told later: a second memory of versions, for a notice that says "nothing to do".
- **Consequences:**
  - It is told at one start only. If nobody logs in to the desktop at that start, or only the Steam session is used (XDG
    autostart does not run there, D-110), it is not told. The page always shows the running version.
  - Developer builds of one version have one number and are not told. Nor is a change from stock Bazzite.
  - A full or read-only `/var`: the update is told at the first start that can note it.
  - A real first start after an update (0.1.8 to a lab-only 0.1.9) wrote the note `updated` with both versions, and the next start
    `none` (VIRTUAL). KDE Plasma's notice is **[UNTESTED]**.
- **Evidence:** E-311; `image/files/usr/libexec/tgos/tgos-failed-updates` (`updated_from`), `src/tgos/dashboard/notice.py`,
  `tests/test_failed_updates.py`, `tests/test_login_notice.py`, [record](../evidence/fixes/updates-page/README.md).

### D-157

**An older version is pinned at the shutdown when a change of the running one would push it out**

- **Status:** accepted. UNIT (E-314); the boot menus were made by the real ostree 2026.4 in a chroot. VIRTUAL: steps 1 and 2 of the
  VM case passed in a lab VM ([records](../evidence/fixes/keep-version/vm/README.md)).
- **Context:** ostree keeps the running version, the loaded one and pinned ones, and removes the others when it writes the boot
  menu at the shutdown. After an update that leaves the version before. A local change (`rpm-ostree install`, a kernel parameter)
  loads the RUNNING version once more, and after the restart both entries are that version ([KI-181](known-issues.md), seen on the
  development PC). The version gone back to is lost in the same way when an update is loaded before the restart
  ([KI-180](known-issues.md)). A player then finds nothing to go back to when that version causes trouble.
- **Decision:**
  - `tgos-keep-version.service` runs `/usr/libexec/tgos/tgos-keep-version` at each shutdown, right before ostree's finalize step (the same
    ordering as [D-135](#d-135)'s unit). It uses only the `ostree` command: rpm-ostree's service cannot be started during a
    shutdown, and bootc names no image for a version with local changes.
  - If neither the running version nor one that somebody pinned can be gone back to, it pins one that can: another image than
    the loaded one, not on the list of skipped versions, and no newer than the running one. One version at most.
  - At the next shutdown with something loaded it looks again, and removes its pin when the running version is enough.
  - A pin that is not its own is never changed. Its own are in `/var/lib/tgos/kept-version.json`, with the time of the file that holds the pin,
    so that a pin which a person removed and set again is the person's.
  - Space comes first. ostree makes room on `/boot` by removing an old version early, but never a pinned one. So nothing is kept
    when `/boot` has no room for the loaded version's kernel, or the disk has less than 10 GiB beside the 3 % that ostree leaves
    free. With nothing loaded and less than 5 GiB, the version that TGOS keeps is removed.
  - Any error is one line in the journal. The shutdown and the loaded version go on.
- **Rejected alternatives and why:**
  1. Only explain `sudo ostree admin pin` in the guide: who reads that before installing a package? The guide has it for 0.1.8.
  2. Keep three versions always: about a gigabyte or more on every PC, and a `/boot` that is 2 GB, for a case that needs a local change.
  3. Pin at the time of `rpm-ostree install`: there is no hook, and the pin must also go again.
  4. Keep any other version, also a newer one: `ujust tgos-updates hold` is how a person leaves a bad newer version, and the first
     version of this program would have kept that one (first review).
- **Consequences:**
  - The boot menu can have a third line, `(ostree:2)`. greenboot's way back was not made for three; [D-158](#d-158) is needed with this.
  - The kept version is as old as the last update, with the security holes of its day, as the previous version always was.
  - `ostree admin pin` on the version that TGOS keeps already changes nothing. To keep it for good: `--unpin` it, then pin it again.
  - Real shutdowns were seen in a lab VM only (VIRTUAL, [records](../evidence/fixes/keep-version/vm/README.md)). **[UNTESTED]** on a PC.
- **Evidence:** E-314; `image/files/usr/libexec/tgos/tgos-keep-version`, `image/files/usr/lib/systemd/system/tgos-keep-version.service`,
  `tests/test_keep_version.py`, [record](../evidence/fixes/keep-version/README.md).

### D-158

**After GRUB's fallback TGOS itself makes the running version the boot menu's first entry**

- **Status:** accepted. UNIT (E-315); the order was changed by the real ostree 2026.4. VIRTUAL: after GRUB's fallback in a lab VM the
  version that works was the first entry and started again ([records](../evidence/fixes/keep-version/vm/README.md), step 3), also with
  SELinux enforcing ([second run](../evidence/fixes/keep-version/vm/run-selinux/README.md)).
- **Context:** when a version does not start four times, GRUB starts the second entry, and greenboot is to make that the default
  ([D-112](#d-112)). It runs `bootc rollback` or `rpm-ostree rollback`. bootc refuses if the failed version has local changes, so that version
  stays first ([KI-192](known-issues.md)). rpm-ostree puts the entry after the running one first: right with two entries, an even older
  version with three. `record` then took the second entry for the failed one, which can be the wrong one.
- **Decision:**
  - After a start in which greenboot logged GRUB's fallback and whose check passed, `tgos-failed-updates record` makes the running version the
    first entry with `ostree admin set-default`, unless it is that already or a version is loaded (set-default would drop it). It reads the list
    right before, and tries a second time if an update moved the entries meanwhile.
  - The version that did not start is the one that greenboot's line names ("expected deployment ..."). Only without a name in that line is it the second entry.
  - No version is listed while another entry on the PC has the same image: a package or a kernel parameter may be the fault, and
    the list knows images only.
  - `back` and the page Updates look for the first entry of another image that is not listed, also behind a second entry of the
    running image, and say how to go on with the running one of two such entries.
- **Rejected alternatives and why:**
  1. Leave it to greenboot and send a patch: greenboot's missing trigger has one (E-334), bootc's refusal is bootc's, and a PC needs it now.
  2. Do it before the check: a version that fails the check must not become the default.
  3. Never have three entries: a person's own pin makes them too.
- **Consequences:**
  - A choice in the boot menu at the first start after an update becomes the default also on a PC with extra packages, as it did without them
    (greenboot cannot tell it from a fallback).
  - The next start after the fallback is the version that works, also if greenboot's own step failed.
  - SELinux may see `ostree` started from greenboot's service for the first time. In a lab VM, under Enforcing, the order was changed, so
    SELinux did not stop the step, and none of the journal's 19 denials named `ostree`
    ([records](../evidence/fixes/keep-version/vm/run-selinux/README.md); VIRTUAL). What those 19 were was not kept, and auditd's log was not read
    (corrected on 2026-12-22: the run's `ausearch` had read an empty input). On a PC **[UNTESTED]**.
- **Evidence:** E-315; `image/files/usr/libexec/tgos/tgos-failed-updates` (`put_first`, `not_started`, `record`, `plan`), `tests/test_failed_updates.py`,
  [record](../evidence/fixes/keep-version/README.md), cases 12 and 13.

### D-160

**A disk gets 90 s to appear at the start instead of 45 s (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_device_timeout.py`, E-322). No slow start was run with it **[UNTESTED]**.
- **Context:** a start waits for every device of `/etc/fstab` that has no `nofail`. Fedora builds systemd with 45 s for every
  timeout without a value of its own, and this wait takes it too; systemd's own default is 90 s. udev, which finds the disks,
  starts in a Protected Gaming Mode start only after `tgos-protected-hardening.service`. In one lab VM with an overloaded disk
  that service took 26 s, the wait for `/boot` ended 10 s after udev was started, and the start ended in emergency mode (KI-22,
  VIRTUAL, E-073). The longer limit was left undecided then. Since 2026-12-21 the aim is a stable TGOS without a separate question
  for each single change, and this one is a line that is easy to take back.
- **Decision:** `DefaultDeviceTimeoutSec=90s` in `/usr/lib/systemd/system.conf.d/90-tgos-device-timeout.conf`. Only the wait
  for devices changes.
- **Why:** nothing is lost on a healthy PC, where the disks appear within a second or two. A start that gives up 45 s early
  leaves the person in a shell that says "root account is locked".
- **Rejected alternatives:**
  1. No limit. A drive that was taken out of the PC and left in `/etc/fstab` would hold the start up for good.
  2. Starting udev before the hardening unit. The unit closes a capability before the first program an administrator can
     choose runs, and udev's rules start such programs ([D-129](#d-129), PM-2).
  3. A higher `DefaultTimeoutStartSec=`. It would double the wait for every service that hangs.
- **Consequences:**
  - An `/etc/fstab` line without `nofail` for a missing drive leads to emergency mode after 90 s, not 45 s.
  - dracut copies `system.conf.d` into the initramfs, so the initramfs of the next release differs by this file. Its digest is
    recorded with the release as always ([D-106](#d-106), [D-115](#d-115)).
  - udev's own start limit is still 45 s. In the recorded VM udev ran into it as well, so 90 s might not have been enough there.
- **Evidence:** E-322, [the journal of that start](../evidence/fixes/real-pc/status/11-emergency.txt).

### D-161

**A boot menu written by `grub2-mkconfig` uses the console (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_grub_default.py`, E-323). No start from such a menu was run **[UNTESTED]**.
- **Context:** TGOS's boot menu is bootupd's fixed file. Bazzite's `ujust regenerate-grub` and `ujust grub-timeout`, also
  buttons in its Portal, replace it with one that `grub2-mkconfig` writes. That program reads `/etc/default/grub`, which the
  base does not have, and without a setting it takes GRUB's graphical terminal. Since [D-124](#d-124) K-10 fails when PCR 8
  names `gfxterm`, on purpose. So 0.1.9 would have taken the verdict from everybody who had pressed one of those buttons.
- **Decision:** TGOS ships `/etc/default/grub` with `GRUB_TERMINAL_OUTPUT="console"` and nothing else. The image build runs the
  base's own `/etc/grub.d/00_header` with it and stops if the menu would name `gfxterm` or `normal_exit`, if another script of
  the base names them, or if `grub2-mkconfig` no longer reads the file.
- **Why:** the console is what the fixed menu uses already, so the menu looks the same before and after. The rule of D-124
  stays as strict as it is.
- **Rejected alternatives:**
  1. Accepting `gfxterm` when no theme is set. PCR 8 cannot show what an unmeasured path set later (D-124, review RA4-1).
  2. Replacing the two recipes. `sudo grub2-mkconfig` typed from a guide would still lose the verdict.
  3. Changing the base's `/etc/grub.d/00_header`. A file of the base in `/etc` that TGOS edits keeps its old text on every PC
     whose owner touched it, and every new base has to be compared.
- **Consequences:**
  - `ujust grub-timeout` now finds a file and asks once, "Existing GRUB File ... Continue", before it goes on. It puts the
    file back afterwards.
  - A person's own `/etc/default/grub` is kept at updates and wins. With `gfxterm` in it, or without a word about the terminal, a
    menu written from it fails K-10 as D-124 says; it needs the line `GRUB_TERMINAL_OUTPUT="console"`.
  - A menu written before the update keeps `gfxterm` until `ujust regenerate-grub` runs again.
    [install-and-recovery.md](install-and-recovery.md) section 7 says so. K-10's own message names `gfxterm`, but not this remedy.
  - `grub2-mkconfig` writes its texts in English for the console.
- **Evidence:** E-323, [record](../evidence/fixes/grub-mkconfig/README.md).

### D-162

**TGOS sets greenboot's trigger when greenboot cannot (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_unfinalized_trigger.py`, E-325). VIRTUAL: in a lab VM with one layered package an
  update that failed its check was taken back by greenboot after four starts, and without the fix it was not
  ([records](../evidence/fixes/real-systemd/vm-ki186/README.md)). PHYSICAL for the trigger and the count, at the development PC's update to 0.1.10 (E-497); a version that is taken back was not seen on a PC.
- **Context:** greenboot's shutdown step names the loaded update in GRUB's environment, and only then takes back a version that
  fails. On a PC with layered packages it asks rpm-ostree, whose service has ended itself by then and cannot be started during a
  shutdown. It then reports no update and ends well (KI-186, seen on the real PC). TGOS's count of an update's first starts
  ([D-112](#d-112)) runs right after it and reads its trigger.
- **Decision:** when the trigger is empty though an update is loaded (`/run/ostree/staged-deployment` exists), the count's step asks
  `bootc status` for the update's name, by the rule that greenboot itself uses at the next start (the image's digest if bootc names an
  image, otherwise the deployment's checksum), and writes the trigger, `fallback=1`, the count and TGOS's own note in one write.
  A locked update ([D-086](#d-086)) and a running count of greenboot are left alone, as before.
- **Why:** `bootc status` reads the disk itself and needs no service. Everything after the trigger stays greenboot's.
- **Rejected alternatives:**
  1. Keeping rpm-ostree's service running until the shutdown, for example with `IdleExitTimeout=0` in `/etc/rpm-ostreed.conf`, which
     the upstream report names. A service of root would run all day for one question at the shutdown.
  2. Setting the trigger when the update is loaded. An update that is replaced or dropped before the restart would leave a wrong name.
  3. Waiting for greenboot. The fault is reported there ([issue 261](https://github.com/fedora-iot/greenboot-rs/issues/261), open on
     2026-12-22), but installed systems need the way back now.
- **Consequences:**
  - The step's limit is 90 s for each of its two commands instead of the base's 15 s, because bootc may take up to 30 s on a busy disk.
    A shutdown without a loaded update asks nothing more than before.
  - With the trigger, these PCs now behave like all others in one more way: who chooses the previous version in the boot menu at an
    update's first start keeps it, because greenboot takes that start for GRUB's way back and makes the previous version the default.
  - When bootc cannot name the update either, its starts are counted without a name since [D-176](#d-176) (E-357), so GRUB goes back from it. At
    first the journal only said that this update had no automatic way back.
  - If greenboot's own step fails or is killed, systemd skips TGOS's step, as before.
- **Evidence:** E-325, [record](../evidence/fixes/real-systemd/README.md), [lab VM records](../evidence/fixes/real-systemd/vm-ki186/README.md).

### D-163

**A daily update that `uupd` put off is tried again after an hour (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_real_pc_findings.py`, E-327). **[UNTESTED]** on a PC.
- **Context:** `uupd` refuses to update while the network is busy, the battery is low or the PC is under load. Its unit tries three
  times within ten minutes, then not again before the next day or the next start (KI-188). Who downloads games at that time gets
  security fixes a day later, or later still.
- **Decision:** a failure of `uupd.service` starts `tgos-update-retry.timer`. An hour later the update is started again if the journal
  of its last try says "Hardware checks failed", and if the daily update is on, now and after the next start. Each failure starts the
  timer again, so there is at most one round of tries an hour.
- **Why an hour:** a large download is often over by then. Why only after a refusal: `uupd` shows nothing when it refuses, but shows
  "Some System Updates Failed" at every try in which a part failed. A Flatpak that always fails would bring that message all day.
- **Rejected alternatives:**
  1. More tries or longer waits in `uupd.service` itself. The unit would stay "activating" for hours, and `ujust tgos-updates`
     reads and waits for that state.
  2. Raising the limit for a busy network. The check protects games that run at that moment, and that stays right.
  3. Asking `uupd hw-check` before each hourly try. It tells whether the PC is busy now, not why the last try ended.
- **Consequences:**
  - An update that failed for another reason, for example because the server could not be reached, still waits for the next day or the
    next start.
  - The words are `uupd`'s. The image build stops when its program no longer contains them. Its command `hw-check` has the same words, so a
    change in the update's own line alone is not seen, and the update would then wait for the next day as before.
  - After a refusal and then a successful `ujust update` by hand, the update still runs once more within the hour and finds nothing to do.
  - The hour is counted while the PC is awake.
- **Evidence:** E-327, [record](../evidence/fixes/real-systemd/README.md).

### D-164

**Public time servers next to the router (2026-12-22)**

- **Status:** accepted. UNIT (`tests/test_real_pc_findings.py`, E-328). **[UNTESTED]** on a PC.
- **Context:** Fedora's installer replaces the public time servers in `/etc/chrony.conf` with the router when the router offers itself
  over DHCP (KI-189). That is meant for networks with their own time server. A home router may not answer.
- **Decision:** before `chronyd` starts, `/usr/libexec/tgos/tgos-time-sources` reads `/etc/chrony.conf`. When `server _gateway` is its
  only time source, it writes Fedora's own line (`pool 2.fedora.pool.ntp.org iburst`) into `/run/chrony-dhcp`, a folder that chronyd
  reads as well. The router stays a source.
- **Why:** `_gateway` is a name that the installer writes and hardly anybody types. A server, pool, clock or further folder in the
  file is somebody's choice and is not touched.
- **Rejected alternatives:**
  1. Changing `/etc/chrony.conf`. It is the person's file, and a changed file no longer follows the base's updates.
  2. A fix in TGOS's installer alone. It does not reach the PCs that are installed already.
- **Consequences:**
  - Such a PC now asks public servers of Fedora's pool, as every Fedora PC does that got no time server from its router.
  - Who wants the router alone types its address instead of `_gateway`, or masks the step with an empty
    `/etc/systemd/system/chronyd.service.d/20-tgos-sources.conf`.
- **Evidence:** E-328, [record](../evidence/fixes/real-systemd/README.md).

### D-165
**Faults of other projects are fixed as patches for those projects, in the form their rules allow; TGOS does not carry the
patched packages (2026-12-22).**
- **Situation:** general Linux faults are to be fixed too, not only TGOS's own (since 2026-12-21). E-330 to E-332 found
  three and wrote a fix for each: Mesa, KWin, the kernel. Mesa and KWin do not accept text written by an AI, and none of
  the three accepts a submission by one ([rules](upstream/README.md#what-each-project-says-about-ai)).
- **Decision:** each fix is kept in `docs/upstream/patches/` with a page that says what was tested. For Mesa and KWin it is
  a plain change without a commit message, and the page says that its text must not be pasted. For the kernel it is a
  complete patch without a sign-off. The image keeps the base's own Mesa, KWin and kernel.
- **Why:** a fix upstream reaches every Linux gamer and needs no upkeep here. None of the three has run on a real card, a
  real monitor or a real gamepad, and a graphics driver that nobody has tried on hardware does not belong in an image.
- **Rejected alternatives:**
  1. A patched Mesa in the image, because KI-82 ended a game on the development PC. TGOS would have to rebuild Mesa for every
     update of the base, and it is not shown that the change would have saved that session. It can be looked at again after
     a run on the development PC.
  2. Ready-made texts for Mesa and KDE. They would break those projects' rules, and they would carry the maintainer's name.
  3. Only bug reports. The faults are known upstream already (Mesa #16098, KDE bug 530267); what was missing is the cause
     and a fix.
- **Consequences:** the text for Mesa and KDE must be written by a person, by hand. The drafts from E-126 for Mesa become material, not
  text to paste. The patches age: test them again on the then current source before sending.
- **Evidence:** E-330, E-331, E-332, E-333, [record](../evidence/upstream-bugs-2026-12-21/README.md).

### D-175

**A result from the future is not current, a session does not follow the wall clock, and nothing is given that cannot be recorded (2026-12-22)**

- **Status:** accepted. UNIT (E-350, [record](../evidence/edge-cases-1.0/README.md)), with the real programs, the real verifier over
  HTTP and software TPMs.
- **Decided:** 2026-12-22 (E-350), from the list of edge cases for 1.0 ([release-criteria-0.9.md](release-criteria-0.9.md), 6.12,
  8.2, 8.5, 8.7, 11.1, 11.5), and agreed with the security audit, which covers the verifier.
- **Context:** a result carries `issued_at` and `expires_at`, both by the verifier's clock and both signed. The reader compared only
  `expires_at` with its own clock. A PC whose clock chip had gone back to 2001 called every old result of that start valid, and a verifier
  whose clock ran ten years ahead gave results that stayed valid for ten years (KI-200). The verifier counted the age of a session by the
  wall clock too, so a step of the clock kept sessions open or ended them all (KI-201). With a full disk the verifier ended the
  connection without an answer, and one path gave a result that stood in no record (KI-202).
- **Decision:**
  - `result_lifetime` has a state "early": the reader's clock is more than 300 s (`CLOCK_SKEW`) before `issued_at`. `tgos status`, the
    dashboard and `tgos verify-result` treat it as not current.
  - The agent writes down when the result arrived, by the PC's clock (`received_at`, unsigned). Where a result is early or expired and the
    two clocks differ by more than a minute, the texts say so and by how much. Nothing becomes current because of it.
  - The age of a verifier session is counted with `CLOCK_BOOTTIME`.
  - A record that the verifier cannot write is answered with 503 and `Retry-After`, without a verdict. Half a line of the audit log is
    taken back.
- **Rejected alternatives and why:**
  1. No tolerance. Clocks of healthy PCs differ by seconds, and a PC without a network by minutes. A result would be refused for that.
  2. Counting the lifetime from `received_at`. It is unsigned: whoever can write the saved file could make an old result look new.
  3. Asking the verifier for the time on every look. `tgos status` works without a network, and shall.
- **Consequences:**
  - A result can stay current for up to five minutes longer on a PC whose clock is that much behind.
  - A relying party with a clock more than five minutes behind the verifier's refuses every result, and `tgos verify-result` says why.
  - **A verifier cannot tell that its own clock is wrong.** It judges certificates and revocations by that clock. Only the reader sees the
    difference, by the rule above.
  - `issued_at` and `expires_at` stay wall-clock times, because the reader has no other clock in common with the verifier.
- **Evidence:** E-350, `tests/test_edge_attestation.py`, `tests/test_edge_units.py`.

### D-176

**The count of starts is settled at every start, begins right after greenboot's check, and never ends in a version that never worked (2026-12-22)**

- **Status:** accepted. UNIT (E-352, [record](../evidence/edge-cases-1.0/README.md)): a simulation of a PC's starts around the real
  program, in every order of power cuts. GRUB's part of the simulation was compared with the real GRUB (VIRTUAL). A whole VM run, once (VIRTUAL, `c49ddf4`,
  [records](../evidence/fixes/count-next-starts/vm-d176/README.md)): the count was armed in the first start right after greenboot's check,
  greenboot's way back followed a failed count, and a single failing version came to rest at `boot_counter=-2`. Not run: both
  entries with D-176's code (E-273's step 4b). Not shown: a PC, power cuts (every restart was clean), a count with `tgos_left`,
  `rest` not written in the failed start (as after a power cut), the count's PCR 8 events, what a version at rest shows on the desktop. It amends [D-112](#d-112) and [D-135](#d-135).
- **Decided:** 2026-12-22 (E-352), from the list of edge cases ([release-criteria-0.9.md](release-criteria-0.9.md), section 1) and its principle to
  test combinations of failures. Two independent reviews found seven faults in the first version and five in
  the second; each is handled ([review](../evidence/edge-cases-1.0/review.md)). **Amended** on the same day (E-356): the PC comes to rest with a count of
  -2 instead of `boot_success=1`, also with a single version, and an update that is loaded after a failed check is counted. **Amended** once
  more after the review of that change (E-357): a version that used up a whole count gets no further turn, a first entry that nothing speaks
  against gets one, an update that nothing can name is counted without a name, and a choice by hand does not end another version's count.
- **Context:** the way back after a failed version has three parts that do not know of each other. GRUB counts starts and, at the end of
  a count, starts the boot menu's **second** entry, at every start until a check passes. greenboot turns the menu round and clears its
  trigger, but not the count. TGOS starts the count. Each part writes several times, and the power can go between any two writes.
  - After an update that did not start, a power cut in the very start that came back left the menu turned round and the count ended. From
    then on GRUB started the second entry, now the broken version, at every start, for good (KI-207).
  - The count began at a shutdown. A session that ended with a power cut or the reset button had none, and a file system damaged by
    just that is what stops the next start (KI-208).
  - With a single version on the PC, as after an installation, the second entry is "UEFI Firmware Settings". Four starts switched off early
    opened the firmware's settings at every start from then on (KI-209).
- **Decision:**
  - **Settle.** `unfinalized`, which runs before greenboot's check, reads whose starts were counted (`tgos_counted`) and what runs now. If
    the way back is done, it clears the count with the trigger in one write. If it is still to be done, the count starts again, so
    that a power cut brings the PC back to this point and not to the broken version. A version that was chosen in the boot menu stays a
    choice for one start, as in D-135. When the counted version itself runs, as the second entry and at the end of its count, the first
    entry is counted: it may be the version that came back, but also one that never starts (the same image with another kernel parameter,
    or the older version after `ujust tgos-updates back`). An update that takes over a count gets all of its own starts. The first entry is
    counted in the same way when a count has ended, the second entry runs and no note says why: the boot menu was turned round and the power
    went before the count was cleared. When the start in which a person chose the other version was the last one of a count, the version
    counted keeps one start.
  - **Count early.** `tgos-count-after-check.service` runs `arm-next` right after greenboot's check has passed, and after each wake-up from a
    hibernation, which passes GRUB and takes one off the count. The run at the shutdown stays, for a menu that changed in between, and
    `ujust tgos-updates back` counts the older version right before it turns the menu round.
  - **Remember what was left.** `tgos_left` in GRUB's environment names the version that the PC left before it passed the check. No count is
    started whose end would be that version, and the count of a single version is not started at all. The note also says how it was left: because
    GRUB ended its count (`ended:`, and `told:` once the person has been told), or because greenboot went back from it after failed checks.
  - **Come to rest.** When the running version did not pass greenboot's check, and it is the only one or the other one is the one in `tgos_left`,
    there is nothing better to go to. An older version that worked here once and that greenboot went back from is the exception: it reached the check, may
    pass it again, and keeps its turn. One that used up a whole count may never start again, and gets none: before, GRUB
    started such a version at every start, for good, while the other one could be used. `rest` (`ExecStopPost=` of greenboot's check, and before the check of each later start) then sets
    `boot_counter=-2`. GRUB goes on with the first entry and counts on downwards, whatever is cut off, and greenboot takes the number for an
    ended count and restarts no more (tried with the real GRUB and the real greenboot). The desktop of that version may well work. Without
    this, greenboot's own count ended in the second entry, on a PC with a single version the firmware's settings, at every start (KI-227). A check
    that passes removes the count. When a version that may be better is the other one again, the count is 0, and GRUB goes on to it.
  - **An update that is loaded after the check has failed for good is counted**, although the running version has not passed. Without that, GRUB
    passed over it first, and one that never starts then held the PC (KI-227).
  - **An update that nothing can name at the shutdown is counted without a name** (`tgos_counted=unnamed`): greenboot could not ask
    rpm-ostree ([D-162](#d-162)), and bootc did not answer in time. At the end of its count it is the boot menu's first entry, and that names it.
  - **Write it where GRUB reads it.** GRUB reads ext4 without its journal. The review measured that a change was not in its place for about
    30 s. Each change of the environment is followed by `sync -f`.
  - A damaged GRUB environment is written anew, empty (KI-225).
- **Rejected alternatives and why:**
  1. Clearing the count when the other version starts. A power cut before greenboot has turned the menu round would then start the
     broken version again, uncounted.
  2. Changing GRUB's or greenboot's scripts. They belong to the base and change with it, and installed PCs keep their GRUB fragments.
  3. Counting in a file of TGOS's own. GRUB cannot read it, and only GRUB sees a start that ends in the kernel.
- **Consequences:**
  - The cost of D-135 is now paid without a shutdown too: four starts in a row that end before greenboot's check bring the previous
    version, whatever ended them.
  - When greenboot's own count ends without a count of TGOS's beside it (`arm-next` could not write, for example), nothing says that the first
    entry does not work. It then gets a second whole count: eight starts instead of four until the previous version is the default. The journal
    of the start before could tell the two cases apart; it is not read, because it may be missing after a power cut, and the cost is bounded.
  - Between greenboot's passing check and `arm-next` nothing is counted, for a moment. A power cut right there that also damages the
    version is not seen. Apart from the limits below, the simulation finds no other gap.
  - Limits that stay: (a) an update that is loaded while a version runs that was chosen by hand and does not pass the check pushes the last working version off
    the PC. If that update is broken too, no working version is left; and a good one that a person passed over in the
    boot menu gets no start by itself when the version they chose fails the check: the PC rests in their choice. The same holds for a version
    that works but used up its count in four starts that were cut off, when the other one fails the check: it can be chosen in the boot menu,
    and the next update is counted as usual. (b) After `rpm-ostree cleanup -r` in a session and a power cut,
    four starts that end before `unfinalized` still end in the firmware's settings. (c) A PC that
    came to rest in one version stays there also when that version stops starting later, until the other one is chosen in the boot menu. (d) With 0.1.8 as the previous version,
    its own old code settles nothing (KI-207 stays there), and a choice of 0.1.8 in the menu becomes the default (D-135). (e) After
    `rpm-ostree kargs` with a parameter that keeps the PC from starting, greenboot sees one image and does not turn the menu round: each restart
    tries the new entry four times and then starts the old one, until the old entry is made the first one again (`ujust tgos-updates
    back` names the command; *later: `sudo /usr/libexec/tgos/tgos-failed-updates put-first`, [D-376](#d-376); [KI-417](known-issues.md)*). (f) When `arm` cannot write GRUB's environment at a shutdown at all, the update has no
    count. On a PC at rest it is then started at every start, also when it never works, until the other version is chosen in the boot menu.
  - The first start after an installation is not counted, because there is nothing to go back to. D-135 said that it was.
- **Evidence:** E-352, E-356, E-357, E-273's VM case again ([records](../evidence/fixes/count-next-starts/vm-d176/README.md)), `tests/softboot.py`, `tests/test_edge_recovery.py`, `tests/test_unfinalized_trigger.py`.

### D-177

**How the update keys are changed: a version ships the next pair, an old key that is not stolen signs along, and version tags stay (2026-12-22)**

- **Status:** accepted. UNIT (E-355, [output](../evidence/edge-cases-1.0/out/key-changes.txt)): test keys, a small registry, the base's own `skopeo` and
  bootc's own code for signed addresses. VIRTUAL (E-412, [outputs](../evidence/edge-cases-1.0/vm/README.md)): a PC in a VM went through the same changes by its daily
  update. No key of TGOS was ever changed; the first change is planned for the version after 0.1.10 ([D-360](#d-360)). It adds
  to [D-028](#d-028) and to the steps in `.github/workflows/image.yml`; risk R8 in [threat-model.md](threat-model.md).
- **Decided:** 2026-12-22, from the edge cases 9.4 to 9.8 ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** each version ships two public keys, the main one and the spare, and a PC accepts an update signed with one of the two that its
  running version ships. With the pairs AB, BC, CD in a row, each version can follow the one before. A PC that was switched off during two changes
  knows A and B, and the newest version is signed with C: it refuses every update from then on, and the updater only says "Some System
  Updates Failed".
- **Decision:**
  1. The first version with a new pair is signed with a key of the pair before, as until now. A lost main key: the spare signs, and the version ships a
     new spare.
  2. As long as an old key is neither lost nor stolen, it signs each later version too, next to the new main key. Any one valid signature is enough, so
     PCs with the old pair, the new one and the one between accept that version.
  3. When the old key cannot sign any more, the release notes name the last version that it signed. A PC that is two changes behind gets
     there by its number, and from there on by itself ([guide, section 6](install-and-recovery.md#6-updates)).
  4. So the tag of a published version is never deleted, except for a version that must not run any more.
- **Rejected alternatives and why:**
  1. Shipping all former public keys. A stolen key would stay trusted for good.
  2. Keeping a list of revoked keys in `/var`, so that an older version that is started again does not trust them. Older versions do not read such
     a list, and a wrong entry would lock a PC out of its updates.
  3. Signing every version with the spare as well. The spare belongs offline.
- **Consequences:**
  - **Going back trusts an old key again.** The keys belong to the version. After `ujust tgos-updates back`, or a start of the older entry, the PC
    accepts what a revoked key of that version signed, as long as that version runs. A thief also needs the right to publish under the
    project's address. After a theft the release notes have to say: do not go back past this version.
  - An update that was signed with a key before its revocation and is loaded already starts: a loaded version is not checked again. It then takes the
    next version as usual.
  - Old data in the registry is accepted when it is signed with a key that the PC still trusts ([KI-11](known-issues.md)), and refused when it is not. *Later (2026-12-23):* the version after 0.1.10 removes an older version that an update brings ([D-304](#d-304)).
- **Evidence:** E-355, [key_changes.py](../evidence/edge-cases-1.0/tools/key_changes.py); E-412, [lab/key-cases.py](../lab/key-cases.py).

### D-178

**KDE's cache folder gets btrfs's attribute C, so that the desktop opens on a full disk (2026-12-22)**

- **Status:** accepted. UNIT (E-360): the image's own systemd, Plasma and login screen on a real btrfs, no screen, no PC, and SELinux only
  read (the image's policy allows it to `xdm_t` and `unconfined_t`).
- **Decided:** 2026-12-22, from edge case 5.8 ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** KDE keeps pictures in files that KWin and the panel map into memory (`~/.cache/*.kcache`, KDE's `KSharedDataCache`). btrfs writes a
  change to a new place. With no free block left it cannot, and a write to mapped memory has no way to report that: the kernel ends the program
  with SIGBUS. So on a full disk KWin crashed eleven times in two seconds and gave up, and the person saw no desktop, or not even the login screen ([KI-229](known-issues.md)).
  `posix_fallocate`, which KDE calls against this, reserves nothing for the second write on a file system that copies on write.
- **Decision:** `tgos-desktop-cache` runs as the person, before KDE's compositor starts (on the login screen too). It sets the attribute C (`chattr
  +C`) on the cache folder, which new files take over: they are changed in place and need no room. It removes the mapped files that do not have the
  attribute yet, once; they are only a cache. It never stops the login, whatever fails.
- **Rejected alternatives and why:**
  1. Removing the files only when the disk is nearly full. A desktop that runs while a game fills the disk would still crash.
  2. A cache in memory (`XDG_CACHE_HOME` on a tmpfs). It would hold every program's cache, shaders of up to 10 GB too, and lose it at each start.
  3. A reserve file that is deleted when the disk is full. Something would have to notice in time, and a download fills the room again.
  4. A changed KDE library in the image. TGOS builds no packages of the base; the fault is known to KDE
     ([bug 496245](https://bugs.kde.org/show_bug.cgi?id=496245), and [339829](https://bugs.kde.org/show_bug.cgi?id=339829) since 2014).
- **Consequences:**
  - btrfs neither compresses nor checks the content of files with the attribute. That holds for files made in `~/.cache` from now on, also in new
    folders below it, for example a new account's Mesa shader cache. Folders that exist already stay as they are. All of it can be made again.
  - Only `~/.cache` is covered. Another program that maps files elsewhere can still end on a full disk.
  - The home folder's snapshots, if a person makes some, make one more copy of a file at its next change, and that needs room again.
- **Evidence:** E-360, `tests/test_desktop_cache.py` (with a real btrfs), [full_home.sh](../evidence/edge-cases-1.0/tools/full_home.sh),
  [full_login_screen.sh](../evidence/edge-cases-1.0/tools/full_login_screen.sh).

### D-179

**Boot files go to a shared EFI partition only when they fit (2026-12-22)**

- **Status:** accepted. VIRTUAL: the installer's part with real ISOs (E-365), the update's part on a PC in a VM (E-368).
- **Decided:** 2026-12-22, from edge case 3.2 ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** an installation next to Windows on the same disk uses the EFI partition that Windows made, often 100 MB. TGOS's boot files take 14 MB
  there. Neither Anaconda nor bootupd, which copies them at the very end, looks whether they fit. With 3 MB free the ISO of 0.1.8 worked for nine minutes and
  then stopped with "failed to write boot loader configuration"; two of its files stayed on the full partition, Windows' files were as before.
  Later updates need more: bootupd 0.3.2 writes a second copy of the changed folder (`EFI/fedora`, 12 MB) beside the old one and then exchanges the two,
  so that a power cut leaves one of them whole. Without room it leaves the half copy behind (E-368; `apply_diff` in its `filetree.rs`), at
  every start again, and the partition is full for Windows' own updates too.
- **Decision:**
  1. The installer ([shared-efi.ks](../image/installer/shared-efi.ks)) looks at the partition before the first file on it is touched. With less than 30 MB, counting files
     of an old `EFI/fedora` that the installation writes over, it stops and says how much is free, how much is needed, and that no file there was
     changed. 30 MB are the boot files twice and 2 MB, so that a PC that was just let in can take an update by the second rule.
     `lab/image-iso.sh` refuses to build an ISO whose image has more boot files than that.
  2. `bootloader-update.service` first runs `tgos-boot-loader-room` (`ExecCondition=`). When bootupd has a new boot loader and the partition has less room than its files and
     1 MB, the update is put off: nothing is written, the unit is skipped and not failed, and the journal says how much is missing. A half copy that an earlier update left there is
     removed, as bootupd does before it writes. The next start tries again.
- **Rejected alternatives and why:**
  1. A second EFI partition for TGOS on the same disk. Firmware and Windows' own tools expect one for each disk, and Anaconda's automatic layout
     takes the one that exists.
  2. Leave out files, for example the 32-bit ones. The files are Fedora's signed set, and bootupd updates them as one.
  3. Make room by deleting what other systems left there. TGOS does not touch another system's boot files.
  4. 16 MB in the installer, enough for the installation alone (the ISO of 0.1.8 went through with 12 MB, because it replaces Windows' fallback loader).
     Such a PC could never take a new boot loader, and one with a revoked boot loader does not start any more with Secure Boot.
- **Consequences:**
  - TGOS's two new partitions are in the empty space already when the installer stops, as when another Linux uses the same folder. The person
    deletes them before the next try, or gives TGOS a disk of its own.
  - A PC with less room, installed with 0.1.8 or older, keeps its old boot loader until there is room. `tgos status` shows its age (SB-5). No window says so.
  - The second rule looks only when `/boot/efi` is mounted. If it is not, bootupd mounts the partition itself, and nothing looks at the room.
  - bootupd's files may grow: then `lab/image-iso.sh` says so when the ISO is built, and the number has to be raised in one place.
- **Evidence:** E-365, E-368, `tests/test_hands_on.py`, `a-nearly-full-efi-partition` in [lab/install-cases.py](../lab/install-cases.py) and
  `a-new-boot-loader-on-a-full-efi-partition` in [lab/edge-cases.py](../lab/edge-cases.py).

### D-180

**TGOS's initrd measures the start's security state into PCR 11, and K-13 shows it (2026-12-22)**

- **Status:** accepted and built (E-377, UNIT). A lab VM's protected start measured it (VIRTUAL, `c49ddf4`, one run,
  [records](../evidence/posture/e377/vm/README.md)), with an emulated IOMMU (`iommus=1;groups=DMA:6`) and without one (`iommus=0`). K-13 said `unknown` in
  both, because the published initrd that K-10 matched has no `pins_deployment: true`. With that mark set for a developer build's initrd in the verifier's copy of the list,
  K-13 said `pass` with the IOMMU and `fail` without one (VIRTUAL, version 2 of the word, [E-475](../evidence/posture/e475/README.md)). No PC has measured it. K-13 is shown and not counted.
- **Context:** Epic asks for an IOMMU, the BPF LSM, enforced module signatures, lockdown and no kexec (EAC v2), and
  Vanguard and FACEIT ask for an IOMMU. TGOS proved only what the measured command line asked for (K-3, K-4, K-5, IO-1).
  Whether the kernel did it came from the attester's report, which can add a failure but never prove a pass (KI-30,
  [D-023](#d-023)). The trust gap's row "States at run time" and `TGOS-MB-4` asked for a measured record of the states.
  [D-097](#d-097) proposed such a record in the kernel (IMA critical data `iommu`, patch 3, not sent) and rejected a
  user-space event for that proposal, because a program reads the state once and cannot see a change after boot. Since
  [D-129](#d-129) no process can change a group's type after the initrd's check, so one reading holds for what it
  covers; the kernel's record would still cover what it cannot (below). D-180 does not replace D-097's proposal.
- **Decision:**
  - `tgos-measure-deployment` (`99tgos-pin`, D-115) measures one more word into PCR 11, after D-129's check found no
    process with `CAP_SYS_RAWIO` and before the deployment word:
    `tgos-posture:v1;lockdown=..;lsm=..;sig_enforce=..;kexec_load_disabled=..;iommus=N;groups=TYPE:n,...;no_group=CLASS:n,...`.
    It reads the lockdown level and the running security modules from securityfs, `sig_enforce`, the kexec latch from
    `/proc/sys`, the IOMMUs, each IOMMU group's default type, and the PCI devices without a group by the class they
    report. A part it cannot read is `?`, a missing directory too. A word the script could not make at all is measured
    as `tgos-posture:unreadable`, so that a fault in it does not restart every start (the release review). A
    failed measurement stops the start, as a failed deployment word does.
  - The words that D-129's check and the check before it measure (`unpinned:cmdline`, `unpinned:rawio`,
    `unpinned:rawio-holder`) come without a posture word.
  - K-11 accepts the posture word in one place only, right after `enter-initrd`.
  - K-13 judges the word where K-11's words prove something: K-10 matched an initrd marked `pins_deployment`, K-6
    passes, systemd's own reading of the line holds `tgos.mode=protected`, and PCR 11 replays (`pcr11_reading()` in
    `checks.py`). It does so whether or not the deployment is listed. It passes when the kernel is locked down
    (integrity or confidentiality), the BPF LSM runs, module signatures are enforced (`sig_enforce` Y, or lockdown,
    which also refuses unsigned modules: `module_sig_check()`), kexec is disabled, at least one IOMMU runs, every group
    is `DMA` or `blocked`, no PCI device is without a group except the IOMMU's own function (class `0806`)
    and a host bridge (`0600`), and the deployment word after the posture shows that D-129's lock held. A field read as
    `?` makes it `unknown`; a state that falls short makes it `fail`. `unpinned:rawio` and `unpinned:rawio-holder` fail it.
    A `DMA-FQ` group falls short: the kernel picks it only when `iommu.strict` is off (`iommu_subsys_init`), and the
    protected entry sets `iommu.strict=1`, so it shows lazy flushing, in which a device can reach memory freed a moment
    ago (the release review).
  - The states hold for the rest of the start (Linux v7.3): lockdown only rises (`lock_kernel_down`), the list of
    security modules is fixed at boot, `sig_enforce` and `kexec_load_disabled` only switch on, and a group's type
    changes only with `CAP_SYS_ADMIN` and `CAP_SYS_RAWIO` (`iommu_group_store_type`), which D-129's lock takes from
    every process.
- **Rejected alternatives and why:**
  1. Trust the attester's report of the states (today's K-3, K-5, IO-1 remote path). Root writes that report.
  2. Measure the state from the system's root after the switch, for example in a unit of its own. Root can extend PCR
     11 after the initrd, so the word would prove nothing; between the initrd's barriers only the pinned initrd runs.
  3. Read the state before D-129's check. A process that still holds `CAP_SYS_RAWIO` could change a group's type
     after the read (review of E-377).
  4. Count every PCI device without a group as bad. On AMD PCs the IOMMU's own function and often the host bridge have
     no group, so K-13 would fail on healthy PCs (review RP77-1).
  5. Systemd's measured-OS mode or an NvPCR. Measured-OS mode starts `systemd-tpm2-setup`, which makes keys persistent
     in a TPM that Windows shares (D-115, review B1, CONTRIBUTING.md rule 5).
  6. Count K-13 in the verdict now. It has not run on a start; [D-121](#d-121)'s reason for K-11 applies.
- **Consequences:**
  - A verifier from before E-377 reads an E-377 initrd's PCR 11 as "an initrd without TGOS's module": K-11 fails there.
    K-11 is not counted, and no release marks its initrd `pins_deployment` yet.
  - The word is one reading. It says nothing about a device that appears later: Thunderbolt or USB4 tunnels, children of
    Intel's VMD when its driver loads later, SR-IOV virtual functions. Their groups get the type the kernel and the IOMMU
    driver choose then (`iommu_get_default_domain_type()`), not only the command line's default (review RP77-2). `type` is
    a group's default domain, so a later bind to VFIO does not show either. D-097's kernel record would follow these.
  - A device reports its class itself. One that reports a false class to hide without a group is not caught.
  - The word counts group types and names no device. From Linux 7.4 the AMD IOMMU driver gives the GPU in an APU an
    `identity` group whatever `amd_iommu=force_isolation` says; IO-1 exempts exactly that group, K-13 could not (KI-210); since version 2 of the word it can ([D-216](#d-216)).
    Before TGOS boots such a kernel, the word must name the devices of each `identity` group.
  - The word does not say whether the kernel has `CONFIG_BPF_LSM`: the list of running modules shows whether bpf runs,
    which is the state K-5 asks for.
  - Later, after a start has measured it, IO-1, K-3, K-4 and K-5 could take the word as proof on the remote path. That
    needs its own decision, because it changes [D-023](#d-023). *Later (E-476):* [D-219](#d-219) is that decision.
- **Evidence:** E-377, [record](../evidence/posture/e377/README.md), `tests/test_posture.py`, `tests/test_pin_initrd_scripts.py`;
  the Linux v7.3 source lines in the record.

### D-181

**`tgos attest` sends no firmware data that names the PC, and signed results hide its file systems' identifiers (2026-12-22)**

- **Status:** accepted and built (E-379, UNIT). Not seen on a PC or in a lab VM.
- **Context:** the agent sent the whole firmware log. PCR 5's GPT event holds the disk's GUID and each partition's GUID
  and name; PCR 1's boot variables hold the firmware's boot entries with their device paths; an image's device path in
  PCR 4 holds the partition's GUID. The development verifier stores every evidence body, and every signed result showed
  the measured kernel command line with `root=UUID=` and `boot=UUID=`. Each of these names one installation for as long
  as it exists, so results could be linked even where the EK is named by a pseudonym (INV-19). The protocol had planned a
  digests-only upload for PCR 1 and 5 ([protocol §12](attestation-protocol.md#12-privacy)).
- **Decision:**
  1. `tcg.without_private_data()` rebuilds the log from the parsed events with every PCR, type, digest and their order.
     It drops the data of the types that name the PC (GPT, boot variables, handoff tables, platform configuration flags,
     table of devices, non-host records) in every PCR, and of every type in PCR 1, 3, 5 and 6 except those whose data the
     parser binds to the digest (`DATA_KEPT`: separators, action strings, configuration variables), because MB-2 fails an
     event whose data contradicts its digest.
     *Later (E-473, [D-218](#d-218)):* a withheld event of a type whose header tpm2-tools reads keeps an empty header
     (`tcg.WITHHELD_DATA`): an empty UEFI_VARIABLE_DATA for a boot variable, a firmware blob of base 0 and length 0, an
     image load event without a path, an H-CRTM event's fixed text. Without it `tpm2_eventlog` refused the whole log.
  2. An image load event keeps its header and only the device-path parts that `describe_device_path` shows (PCI, ACPI,
     the file path, a firmware volume, a hard drive's partition number). The rest of the path is zeros. The digest is the
     image's Authenticode hash, so nothing changes for replay. `describe_device_path` writes `HD(n,GPT)` without the GUID.
  3. `tgos attest` reads and rebuilds the log after the TPM key step and before its first request. A log the parser
     refuses ends the attestation with nothing sent.
  4. Before it signs a result, the verifier replaces every file-system identifier in GRUB's PCR 8 text and the kernel's
     line with `<uuid>`, wherever it appears in the result, and also where a check cut it short. That covers UUIDs, the
     values of `UUID=`, `PARTUUID=` and `systemd.machine_id=`, and the volume a GRUB `search --fs-uuid` names.
- **Why:** replay needs only the digests. No check reads the dropped data: `tests/test_firmware_log_privacy.py` gives
  every check of every vector the same result with that data gone, random, reversed or taken from another event, locally
  and remotely, and the real verifier gives the same signed result on the sent log. The checks read the command line's
  values, but the relying party that gets the result does not need them.
- **Rejected alternatives:**
  1. Dropping whole events: the PCRs would no longer replay.
  2. A hash of each value in place of the value: one disk would still have one hash, so results could still be linked.
  3. Dropping the data of the bound types too: MB-2 would fail every PC whose firmware puts a configuration variable
     into PCR 1. Such a variable is sent whole (none of the vectors has one).
  4. Taking the identifiers out of PCR 8 in the evidence: GRUB's PCR 8 digest is the digest of the text, and K-6 and K-10
     read it.
  5. An option to send the whole log: nothing reads it; a relying party that wants it can ask for the option later.
- **Consequences:**
  - The stored evidence still holds the file-system UUIDs of GRUB's text and the kernel's line, the device-mapper names
    and UUIDs of IMA's critical data ([D-133](#d-133)), the MOK lists and the certificates of PCR 7, and the EK certificate
    (INV-19).
  - Results show names that people choose (`LABEL=`, a volume group) and device names (`/dev/disk/by-id/...`,
    `ifname=`) as they are; TGOS's lines carry none.
  - A check that starts to read withheld data fails `test_no_check_reads_the_data_of_those_events` first; the data must
    then be sent, with a new decision.
  - `TGOS-PRIV-1` stays partly built: one AK for every verifier (one per verifier since E-380, [D-182](#d-182)), and no
    consent step.
- **Evidence:** E-379, [record](../evidence/privacy/e379/README.md), `tests/test_firmware_log_privacy.py`; review RE79-1
  to RE79-6 in the record.

### D-182

**`tgos attest` keeps one attestation key per verifier (2026-12-22)**

- **Status:** accepted and built (E-380, UNIT). Not seen on a PC or in a lab VM.
- **Context:** the agent kept one AK in `/var/lib/tgos` and used it with every verifier. A signed result names the TPM by a
  pseudonym that each verifier makes with its own secret (INV-19), but it names the AK by its Name
  (`subject.ak_name`), and that Name was the same in every verifier's results. Two relying parties that use two
  verifiers could link a player's results through it.
- **Decision:**
  1. The agent keeps an AK for each verifier in `/var/lib/tgos/aks/<32 hex digits>/`: the start of SHA-256 over a label
     and the verifier's identity. The directory's name does not show the verifier. `aks/` and each directory have mode
     0700, the private blob 0600; the state directory keeps its own mode (TGOS's tmpfiles rule makes it 0755 for the
     dashboard).
  2. A verifier is its URL: the scheme, the host (lower case, no final dot, an IP address in its short form, a name
     outside ASCII in IDNA), the port (the scheme's default when the URL names none) and the path (RFC 3986's
     normalisation: escapes of unreserved characters decoded, other escapes in upper case, dot segments removed, no
     trailing slash). User info is not part of it. A URL with a query or a fragment, or with a port that is no number, is
     refused before the TPM is used.
  3. The AK of a verifier is loaded or made under a lock of its directory, so two runs at once make one AK.
  4. The AK that older versions kept in `/var/lib/tgos` itself is neither used nor removed. The lab's malicious agent
     (`lab/suite/guest/tamper_agent.py`) still uses it.
- **Why:** the AK is a child of the EK and is made by `tpm2_createak`; nothing is stored in the TPM, so a key per
  verifier costs one key generation the first time and a file. A verifier needs no change: it already makes each session
  prove the AK with a credential for the EK.
- **Rejected alternatives:**
  1. A new AK for every session: a relying party could no longer pin a PC's AK with `tgos verify-result
     --expect-ak-name`, and every attestation would wait for an RSA key generation.
  2. One AK per verifier key: the agent learns the verifier's key only from its answer, after it has sent the AK.
  3. Taking the old AK over for the configured verifier: the results that other verifiers already have would stay
     linked to that verifier's future ones.
  4. An AK under the storage hierarchy, whose quotes hide the TPM's reset and restart counters: planned in
     [protocol §12](attestation-protocol.md#12-privacy); it needs the SRK's public area in the evidence and a change of
     the verifier.
- **Consequences:**
  - The AK Name in a PC's results changes once, at the first attestation with this version. A relying party that saved
    a Name with `--expect-ak-name` must save the new one. Two spellings that normalise differently (an IPv4 address in a
    short form such as `127.1`) are two verifiers.
  - Two verifiers behind one URL, with two signing keys, share an AK.
  - The AK Name was one linker among several (review RA80-1, RA80-2). A signed result still carries the TPM's clock,
    reset and restart counters in `quote.clock` (an AK in the endorsement hierarchy does not hide them), digests over
    PCR 0 to 9 in `boot.boot_seal`, the TPM's firmware version and the kernel's line; verifiers that compare what they
    were sent also have the EK certificate, the PCR values and digests, the MOK lists and the IMA list. Results are not
    unlinkable, and the documents must not say so.
    *Later (E-382, [D-184](#d-184)):* results carry no clock, counter, digest over PCR 0 to 9 or EK subject any more;
    D-184 lists what they still show.
  - `TGOS-PRIV-1` stays partly built: no consent step, and those linkers.
- **Evidence:** E-380, [record](../evidence/privacy/e380/README.md), `tests/test_ak_per_verifier.py`; review RA80-1 to
  RA80-8 in the record.

### D-183

**A listed GRUB build that lacks published security fixes stays accepted; SB-5 shows what it lacks (2026-12-22)**

- **Status:** accepted and built (E-381, UNIT). Not seen on a PC or in a lab VM.
- **Context:** on 2026-12-08 the GRUB 2.18~rc1 announcement listed 16 CVEs, in file systems (XFS, ZFS, Btrfs, HFS+),
  LUKS, the network stack, the xz decoder and the graphical menu. For two of them the announcement says that they run
  code under Secure Boot. Fedora ported the fixes as grub2-2.12-84.fc45 (update FEDORA-2026-42f7acc23b, stable
  2026-12-21). K-1 and MB-2 accepted only 2.12-81 and 2.12-83, which lack them. Every installed TGOS PC boots 2.12-83
  today (the 0.1.8 and `dev` images carry it), so a K-1 that refused it would turn every TGOS and Fedora 45 PC
  `not_met` at once, with no update to install. But a GRUB that runs code under Secure Boot can extend PCR 8 and PCR 9
  as a published boot would and then start another kernel. MB-2 and K-10 cannot tell, and a verdict that says nothing
  about it claims more than it shows. The flaws need input that GRUB reads: its configuration, a file system, a
  crypto disk header or network packets. Root on the PC, or anyone with the disk, can write those.
- **Decision:**
  1. 2.12-84 is added to `data/reference/grub-allowlist.json` from Fedora's signed package (OpenPGP signature checked
     against only Fedora 45's key, payload digest checked), so that a TGOS image that carries it passes the build's
     reference-list step and K-1.
  2. An entry of the list can name the published fixes that its build lacks (`lacks_fixes`: the advisory, the
     version of the listed build that has them, the day they were made public, the CVE ids, the source). 2.12-81 and
     2.12-83 name FEDORA-2026-42f7acc23b. `tools/refvalues.py grub-lacks-fixes` writes the field, and `verify-grub`
     requires that `fixed_in` names another listed build of the same package that does not lack the same fixes.
  3. K-1 keeps accepting such a build. A new check, **SB-5**, shows it: WARN when the GRUB in the TPM-bound PCR 4
     boot path lacks fixes, PASS when it lacks none, n/a without a listed GRUB, and UNKNOWN when another installed list
     names fixes for it in a form this version cannot read. SB-5 is not counted (not in `VERDICT_CHECKS`).
  4. In local appraisal, where every installed deployment's list and `/etc/tgos/grub-allowlist.d` are joined, the
     fixes a build lacks are those of every list, and an advisory's CVE ids are joined too: an older list cannot hide
     what a newer one records. An extra list whose field cannot be read keeps its builds for K-1.
- **Why:** the list already says which GRUB builds are Fedora's; saying which published fixes each lacks is a fact
  of the same kind, checked when it is written. Showing it now, and counting it later, warns relying parties without
  failing PCs that have nothing to install.
- **Rejected alternatives:**
  1. Withdraw 2.12-81 and 2.12-83 from K-1 now: every installed PC would fail until it starts a version with 2.12-84.
  2. Count SB-5 now: the same.
  3. Read the GRUB's SBAT generation instead: Fedora's fixed GRUB declares `grub,5` like the old ones (KI-211), so
     SBAT cannot tell them apart.
  4. Keep the flaws in a list of their own: each flaw belongs to builds, and the join across installed lists already
     exists for builds.
- **Consequences:**
  - Every current TGOS PC, and every Fedora 45 PC on 2.12-81 or 2.12-83, shows SB-5 as a warning until it starts a
    version whose GRUB is 2.12-84 and the EFI partition holds that GRUB. The verdict does not change.
  - Counting SB-5, or withdrawing a build from K-1, needs a new decision. The earliest is when a released TGOS version
    with GRUB 2.12-84 has been the stable version for 30 days. *Later:* [D-332](#d-332) is that decision; the day is 2027-01-22.
  - The shim list has no such field yet.
  - Somebody must add the field when Fedora publishes the next GRUB fix; nothing does it by itself.
- **Evidence:** E-381, [record](../evidence/boot-loaders/e381/README.md), `tests/test_grub_fixes.py`; review RG81-1 to
  RG81-9 in the record.

### D-365

**The TPM certifies the attestation key with keys that only this session's verifier and this TPM know (2026-12-23)**

- **Status:** accepted and built for 0.9 (E-710, UNIT with a software TPM). Not run on a physical TPM **[UNTESTED]**.
- **Context:** the verifier has to know that the key which signs a quote (the AK) is inside the TPM whose maker's certificate it has checked. Until now one step said so: the TPM releases a secret only for a key that it holds
  (`TPM2_ActivateCredential`). CVE-2026-6726, public since 2026-08-11, breaks that step on many TPMs without their maker's newest firmware: an administrator of the PC can make the TPM release the secret for a key of which it has only the
  public half (KI-405). The private half is then a file, and signs a quote about any start that its owner likes.
- **Decision:**
  1. For each session the verifier makes three fresh HMAC keys and wraps each for the TPM's endorsement key. The TPM takes them in (`TPM2_Import`) and certifies the AK with each (`TPM2_Certify`). This is the TCG's "EK-based key attestation".
  2. The verifier checks each statement: the HMAC; that it is one of `TPM2_Certify`; that this session's key under this EK signed it; the AK's Name; and the AK's Qualified Name as a child of the EK. The last one is the TCG's own remedy: a TPM with the
     flaw can be made to certify an outside key too, but then its Qualified Name equals its Name, "if (and only if)" the key is not inside.
  3. TPM-1, `hardware_trust` and `subject.ek_pseudonym_bound` need the proof. `tgos verifier` enforces it. With `--key-proof-check report` an operator accepts a *missing* proof, for PCs that cannot be updated yet. The signed result then says `missing`, and
     `ek_pseudonym_bound` stays false. A proof that is there and does not hold fails always. The operator's choice is not the reader's: `tgos verify-result` names every result whose proof is not `certified`, also one of a verifier before 0.9, and refuses it with
     `--require-met` and `--require-baseline`, because both ask for a physical TPM.
  4. The credential stays. It still carries the secret of the nonce, and with it a client has two different proofs to break.
  5. The agent lets its TPM use only a key of exactly this kind. The verifier's answer is not signed, and with another kind of key (without `noDA`) whoever sent it could make the TPM count wrong tries, up to a lockout, which Windows' BitLocker with a PIN feels too.
- **Why it does not lock out good PCs:** it needs no list of good firmware, so a TPM of an unknown version is treated like every other. The TCG's profile for PCs makes both commands and HMAC keys mandatory
  ([version 1.06](https://cdn.trustedcomputinggroup.org/production/PC_Client_Specific_Platform_TPM_Profile_for_TPM_2p0_Version_1p06_pub_dfe1482304.pdf), and 1.04 and 1.05 before it). If a TPM does not do a step all the same, the agent says which one, the result says `failed`, and the operator can see it.
- **Old and new versions together** (tried with the real 0.1.9 on both sides, [runs](../evidence/tpm-reference-code/runs/old-and-new.txt)): a PC with 0.1.9 gets `not_met` from a new verifier, with the advice to update TGOS. A new PC works with a verifier of 0.1.9. No
  waiting time before the new verifier insists: the attack leaves out the proof just as an old agent does, so a grace period would be the hole itself. TGOS's verifier is a development verifier, and no game relies on it today.
- **Rejected alternatives and why:**
  1. *Refuse TPMs whose firmware is on a list.* AMD and Intel do not say which TPM version is repaired ([D-367](#d-367)), so the list would refuse good PCs or miss bad ones.
  2. *`TPM2_CertifyCreation` with the same one-time keys.* The TCG offers it beside `TPM2_Certify`, and the flaw does not touch it. It needs the AK's creation data, which exists only from the moment the AK is made. The PCs that have an AK have not kept it, so each would need a
     new AK. For `TPM2_Certify` the TCG says that the comparison of the names is enough.
  3. *A quote signed with the one-time key itself, in place of the AK's.* Nobody but the verifier could check such a quote later. The statements of `TPM2_Certify` carry the firmware version as well, so that is no reason for it; TGOS does not use the version there, because it decides nothing
     ([D-367](#d-367)).
  4. *Drop the credential and use only the new proof.* One round trip and one change of the protocol more, for no gain that we know of.
  5. *The credential under the TCG's new label "IDENTITY2".* The TCG's advisory offers it, but only a repaired TPM opens such a credential. It would shut out every PC whose maker has no update yet.
- **Consequences:** an attestation is about half a second longer with a software TPM (0.6 s instead of 0.1 s between challenge and answer). On a chip it adds three RSA decryptions and about 120 short commands (27 runs of tpm2-tools; counted with swtpm), and how long that takes is not measured. `tgos session` ([D-350](#d-350)) does all of it again for each question during a game: 0.8 s instead of 0.2 s with a software TPM. Once would be enough for one attestation key, if a verifier remembered it; that waits for a measurement on a real chip (roadmap, task 15). An operator who made results with a verifier before 0.9
  does not know whether the AK in them was in the TPM. The TCG recommends new attestation keys after a repair. TGOS needs no step for that: nobody certifies its AK for later, and every session proves it anew. Whoever saved an `ak_name` or a pseudonym from an
  older result to compare with should take it again from a result with `"proof": "certified"`.
- **Evidence:** E-710, [record](../evidence/tpm-reference-code/README.md); [attestation-protocol.md §7](attestation-protocol.md#7-cryptographic-bindings-the-core-of-the-protocol); [INV-09](security-invariants.md#inv-09).

### D-366

**An answer has 30 seconds, not 120 (2026-12-23)**

- **Status:** accepted and built for 0.9 (E-710, UNIT).
- **Context:** on a TPM with CVE-2026-6727 the time of each RSA decryption tells a little about its content. By the TCG's guidance an attack needs about one decryption for each bit of what it wants to read, and a verifier should set a strict time limit
  and give several challenges at once, because a TPM does one thing at a time. ST writes that the average number of decryptions takes about two hours on its chips.
- **Decision:** the last byte of the answer must arrive within 30 s of the challenges (`tgos verifier --answer-limit`, 1 to 60). The time that a complete answer waits for one of the verifier's two appraisal slots does not count, because that is not the PC's doing. After 60 s of waiting the verifier answers `503`, and the PC starts again with a new session. A session has four
  challenges: the credential and the three keys of [D-365](#d-365). An attack needs at least the three keys.
- **What the number means:** three keys of 2,048 bits are about 6,100 decryptions. In 30 s that needs a TPM that does one in 5 ms. We know of no measurement of a flawed TPM's time, so this is arithmetic, not a proof. An honest PC needs a small part of the time: 0.6 s with a software TPM, and
  all attestations in the lab took 0 or 1 s before the key proof was added.
- **Rejected alternatives and why:**
  1. *An endorsement key on an elliptic curve*, which the flaw does not touch. It is the better remedy, and the TCG names it first. But a TPM that may use either key has two names, which [D-123](#d-123) ended on purpose, and the verifier cannot tell from the certificates that both are one TPM.
     A change to that key for every PC would give each a new pseudonym, and a PC whose TPM has no certificate for it could not take part. It stays open for a version after 0.9 (roadmap).
  2. *10 s.* A slow chip with a long start-up log on a slow line could miss it. No physical TPM's time with the key proof is known yet; when it is, the limit can go down.
  3. *More keys.* Each costs an honest slow chip time as well. The option to change is `KEYS` in `src/tgos/tpm/keyproof.py`.
- **Consequences:** a PC that is stopped in the middle of an attestation (asleep, or a very slow line) gets a refusal that says why, and has to try again. The lab's case P-04 hands evidence in 5 s after the limit and needs the refusal that names it; before, it waited for the end of the session. It has not run since.
- **Evidence:** E-710, [record](../evidence/tpm-reference-code/README.md); [INV-07](security-invariants.md#inv-07).

### D-367

**Which TPM firmware has the flaws is told, and never decides (2026-12-23)**

- **Status:** accepted and built for 0.9 (E-710, UNIT). It continues [D-047](#d-047).
- **Context:** the makers say in different ways which firmware is repaired. Nuvoton and ST name versions that the TPM itself reports. Intel names versions of its Management Engine, which the Windows pre-check cannot read. AMD names versions of AGESA, a part of the BIOS that Linux does not show. Others say nothing that we found.
- **Decision:**
  1. `tgos status`, the dashboard and the Windows pre-check show a note. It is a warning only when the maker's list names this very version: by the TPM's own version (Nuvoton, ST), by the Management Engine's, which Linux shows (Intel), or, for AMD, by a BIOS older than
     2026-05-08, the day AMD gave the first repair to the board makers. It names where the maker's repair comes from (the BIOS for AMD, the Management Engine's own update for Intel, the TPM's firmware for a separate chip) and says to have the BitLocker key ready.
     Where the maker names no update at all (ST33TPHF2E and ST33TPHF20), it is an information that says so.
  2. When nobody says, it is an information in plain words, not a warning. It names what to compare.
  3. A remote result has check **TPM-2** with the version in the quote. So it can judge only Nuvoton's and ST's chips; AMD's and Intel's firmware TPMs are always `unknown` there. It says `pass` only when the TPM certified the key that signed the version. It is shown and not counted, and it is no part of TGOS baseline 1.
  4. **An unknown version leads to nothing else.** The verdict does not change. What the flaw would allow is met by [D-365](#d-365) and [D-366](#d-366), which are the same for every TPM.
- **Rejected alternatives and why:**
  1. *Count it.* Every AMD and Intel firmware TPM would be `unknown`, and an unknown counted check means `not_met`: nearly every gaming PC would be refused, the repaired ones too.
  2. *Take the TPM's version of a known repaired PC for the line.* We have no such PC, and AMD's notice gives no TPM version. A wrong line would be a false claim about somebody's PC.
  3. *A warning for every PC with an AMD BIOS after 2026-05-08.* The board makers brought the repair later than AMD; which BIOS has it cannot be read. A warning that is mostly wrong teaches people to ignore warnings.
- **Consequences:** the lists are dated (2026-12-23) and need care when a maker changes its notice (`src/tgos/status/tpmrefcode.py`).
- **Evidence:** E-710, [record](../evidence/tpm-reference-code/README.md).

### D-184

**A signed result carries no value of the TPM's clock, no boot digest and no EK subject (2026-12-22)**

- **Status:** accepted and built (E-382, UNIT). Not seen on a PC or in a lab VM.
- **Context:** after [D-182](#d-182) two verifiers' results name two AKs, but a signed result still carried values that
  are the same for one PC at every verifier and differ between PCs of one build: the quote's `TPMS_CLOCK_INFO` in
  `quote.clock` (the milliseconds the TPM has run since it was last cleared, its reset counter, its restart counter), the
  boot seal's digests over PCR 0 to 9 in `boot.boot_seal` (`boot_aggregate`, `replayed_pcr0_9`, `tpm_pcr0_9`; the same
  from start to start while the firmware and its settings stay), and the subject of the EK certificate and of CA
  certificates that the TPM supplies in `platform.ek_chain`, where a maker may write a serial number. Two relying parties
  could link a player's results through any of them, whatever pseudonym each verifier gives the TPM (INV-19). The result
  file that `tgos attest` saves, `latest.json`, is what a player gives a relying party for `tgos verify-result`.
- **Decision:**
  1. The signed result has no `quote.clock`. The verifier still reads the clock from the quote it checked. In place of
     the counters the result has `quote.counters_tag`: the first 32 hex digits of an HMAC-SHA-256 with the verifier's
     pseudonym key of a label, the TPM's pseudonym and the reset and restart counters. It is the same in one verifier's
     results of one start, changes with a TPM reset or restart (a resume from sleep, also one where the firmware starts the
     TPM afresh, CVE-2018-6622), and differs between verifiers.
  2. `boot.boot_seal` keeps `state`, `detail`, `algorithm` and `ima_entries_bound`. The verifier still compares the seal
     and the checks still use it.
  3. `platform.ek_chain` names the EK certificate as "EK certificate", without its subject, and a CA certificate by its
     subject only when the same certificate is in the verifier's own trust set; a CA certificate that only the TPM
     supplied is "a CA certificate that the TPM supplied". The anchor is named as before.
  4. The verifier's audit record of an appraisal (`appraised` in `audit.jsonl`) keeps the whole seal and the quote's
     clock, for its operator, who receives the whole evidence anyway.
  5. The agent adds nothing of its own quote's clock to the result it saves or prints. `tgos attest --json` prints the
     signed result with `agent_check`, `authenticated` and `verifier_url` only, not the start's `boot_id` or the time of
     arrival by the PC's clock (`received_at`), which stay in `latest.json`.
  6. The lab's P-04 (`lab/suite/physical.py`), which checks that the TPM's clock goes on between two attestations, reads
     the clock from the audit record of the verifier it starts, or from the signed result of a verifier before E-382.
- **Why:** none of the removed values is needed by a relying party to judge a result: the verdict and the checks are
  signed, the seal's state says whether PCR 0 to 9 were extended after the kernel started, and the trust set says which
  maker certified the TPM. The dashboard compared the signed reset counter with this start's to tell a result of this
  start from an older one; it uses the start's `boot_id` that the agent records next to the result when there is no
  counter (as `tgos status` always did). `boot_id` is unsigned, but only root writes `latest.json`, and a result is
  meant to be relied on for 600 seconds (`RESULT_TTL`).
- **Rejected alternatives:**
  1. Keeping the reset counter for the dashboard (the first version of E-382): it is the strongest of the linkers, one
     number for the whole start that grows by one each start, and the dashboard does not need it (review RL-4).
     Dropping the counters without a tag: a relying party could no longer see a reset or a resume between two of its
     results, which the threat model names as its way to watch for the S3-resume PCR reset.
  2. The agent keeping its quote's clock unsigned next to the result for its own readers (the first version of E-382):
     the saved file is the one a relying party gets (review RL-1).
  3. A digest of the seal made with each verifier's secret: no reader needs one.
  4. An AK under the storage hierarchy: the TPM then hides the reset and restart counters and the firmware version in
     the quote with a value of the key, but not the clock. Still planned for the firmware version
     ([protocol §12](attestation-protocol.md#12-privacy)).
  5. Leaving out the PC's own configuration that the checks show (below): a relying party needs to know why a check
     fails, and the values are those of the checks.
- **Consequences:**
  - A relying party that read `quote.clock` or the seal's digests from a result finds them no more; the format's name
    (`tgos-attestation-result/1`) is unchanged. Results of older verifiers still carry them, and the dashboard still
    reads the reset counter there.
  - What a signed result still shows that one PC has and the build does not decide (review RL-5, RL-7): the TPM's maker,
    model and firmware version (`quote.tpm_firmware`, so a relying party can refuse a TPM firmware with a known flaw);
    the number of IMA entries the TPM binds (`ima_entries_bound`, and the counts in MB-1's and K-12's texts, which change
    during a start); the words that the user added to the kernel's line (UUIDs are `<uuid>`, D-181); the subjects of the
    user's own MOK certificates (SB-2, SB-3, `boot.authorities`), which a locally made key can make unique for years;
    K-12's unknown modules with their digests, PM-2's processes, IO-1's devices and MB-2's device paths when those checks
    fail; and, when the EK certificate's chain cannot be established, TPM-1's detail with the issuer it could not find.
    The file that `tgos attest` saves (`latest.json`) also carries the unsigned `boot_id`, the same at every verifier
    during one start, and `received_at` by the PC's clock; `tgos status` and the dashboard read them there. What
    `tgos attest --json` prints, the answer a launcher hands on, has neither: a relying party should be given that, not
    `latest.json`.
  - Only against parties that receive results. A verifier's operator still gets the EK certificate, which names the
    TPM, the quote with its clock, the PCR values, the event log and the IMA list; two relying parties that each run a
    verifier can link a player through those (review RL-6).
  - `TGOS-PRIV-1` stays partly built.
- **Evidence:** E-382, [record](../evidence/privacy/e382/README.md), `tests/test_result_linkers.py`; review RL-1 to RL-8
  in the record.

### D-190
**TGOS ships no made-up microphone for games that crash without one (2026-12-22).**
- **Status:** working default; not confirmed yet.
- **Situation:** PipeWire 1.6.12, which 0.1.8's base has, no longer names an output's monitor as the default microphone. By one
  report, a Linux game with the FMOD sound library then crashes at start on a PC without a microphone (KI-220). A silent virtual source, set up in
  the image for everybody, would probably avoid that.
- **Decision:** nothing is changed in the image. The ways out for one game are in the list of known issues.
- **Why:** the crash was not reproduced here, so neither the cause nor the cure is shown. A made-up microphone would appear in the
  device list of every program, and voice chat would pick it on a PC without a real one: the others hear nothing, and nothing says why.
- **Rejected alternatives:**
  1. The virtual source, for the reasons above.
  2. The variable `FMOD_ALSA_DEVICE=pipewire` for every program. It changes the sound path of all games with FMOD, also of those that
     work, and nobody has tried that.
  3. Going back to PipeWire 1.6.11, or taking the change out. It was made on purpose: a program that asks for the microphone should not get a
     recording of what is being played.
- **Consequences:** a player with such a game has to find the way out in the documents. Look at it again when PipeWire or FMOD
  answers, or when the crash is seen on a TGOS PC.
- **Evidence:** E-402, [notes](upstream/pipewire-fmod-no-microphone.md).

### D-195

**A copy of the system's disk is told at each login (2026-12-22)**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-22, from edge case 3.6 ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** people move to a larger disk by copying the old one block by block, and leave both in the PC. Every UUID then exists twice: the EFI
  partition's, `/boot`'s, the system's. In a VM the running system came from the one disk and `/boot` from the other (E-410, KI-231).
- **Decision:** the user unit `tgos-twin-disk.service` runs at the start of the desktop session. When `/boot`'s UUID is on more than one disk it shows a
  notification that stays, names the disks, and says to unplug one of them. It only reads.
- **Rejected alternatives and why:**
  1. Choose the right disk at the start. Nothing in the system knows which one that is: GRUB, the initramfs and `/etc/fstab` know UUIDs only, and the copy has the same
     partition ids too. The firmware knows, but does not say it in a form that Linux programs use for mounting.
  2. Give one of the two new UUIDs. That changes a disk that the person may want to keep as it is, and TGOS cannot know which one.
  3. The system's UUID instead of `/boot`'s. A btrfs may rightly be on several disks, which then share its UUID.
  4. Refuse updates while both are connected. The update in the VM went through, and a PC that gets no updates for a reason that is easy to
     overlook is worse off.
- **Consequences:** the person has to act. A copy on a USB disk is told as well, for it is the same problem. A `/boot` on a software RAID is not looked at.
- **Evidence:** E-410, `tests/test_twin_disk.py`.

### D-196

**An old installation's boot loader waits for the base's newer bootupd; TGOS does not move the menu itself (2026-12-22)**

- **Status:** accepted. VIRTUAL.
- **Context:** where ostree still writes the GRUB menu, bootupd 0.3.2 stops at the menu's link before it updates anything, and its own move to a fixed
  menu, which the base runs after the update, is never reached (E-420, [KI-233](known-issues.md)). bootupd 0.4.1 follows the link (read in its source,
  `src/grubconfigs.rs`, which has a test for it). Fedora 45 has it in testing since 2026-12-07.
- **Decision:** no change of TGOS. The next base that carries bootupd 0.4 repairs it. In a VM the same service with 0.4.1 updated GRUB, also with
  [D-217](#d-217)'s program, and moved the menu, and the next protected start passed K-10 (E-423).
- **Rejected alternatives and why:**
  1. `tgos-boot-loader-update` runs `bootupctl migrate-static-grub-config` before the update. By hand that works (E-420). But then an old GRUB reads the new
     menu until the update after it has succeeded. The base does it in the other order, and that GRUB may be years old.
  2. Take 0.4.1 from Fedora's testing into TGOS's image. The boot loader's updater would then differ from the base's, for a fault that leaves the PC working.
- **Consequences:** until then GRUB on such a PC stays as old as it is, and SB-5 says so. Going back from a version with 0.4 to one with 0.3.2 makes
  `bootloader-update.service` fail there (KI-234).
- **Evidence:** E-420, E-423, [output](../evidence/edge-cases-1.0/vm/an-old-boot-menu-and-a-newer-bootupd.txt).

### D-197

**Runs of days are done in a VM that moves between GitHub's machines, and its running hours count (2026-12-22)**

- **Status:** accepted.
- **Decided:** 2026-12-22, from the edge cases 1.2, 5.13 and 11.7 and the criterion of seven days without a restart ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** no machine of the project stays on for a week. The development PC is a private PC in everyday use and is not available for such a run, a cloud container ends when nobody
  works in it (that ended the first try of twelve hours at the password prompt), and GitHub ends a job after six hours.
- **Decision:** at the end of a job QEMU stops the VM and writes its memory into a file; the next job goes on with it on another machine
  ([.github/workflows/lab-long.yml](../.github/workflows/lab-long.yml), `lab/long-run.py`). The kernel, the services and the desktop in the VM stay the same start: its
  `boot_id` is compared after each move. Only hours in which the VM runs are counted, never the pauses. The result names the number of moves.
- **Rejected alternatives and why:**
  1. A clock in the VM that runs faster. QEMU's `-icount` was tried in five runs for the password prompt, and none was usable; and memory that a service loses
     grows with the work done, not with the clock.
  2. Several runs of five hours, added up. A fault that needs a day to grow would never show.
  3. A week on the development PC. Tests that a person would have to run are left out ([Left out](release-criteria-1.0.md)).
- **Consequences:**
  - The states of the VM are artifacts of a public workflow run for a day, the disk as installed for ten. They hold the published developer build and keys made for this one VM.
  - Each move is a pause of about ten minutes that the VM's clock does not see. The lab sets the time of day afterwards, so a fault that comes from a wrong clock would be the lab's.
  - It stays VIRTUAL. Nothing is said about a graphics card, a real TPM or heat over seven days.
- **Evidence:** E-425.

### D-198

**With a full disk the journal of a start stays in memory (2026-12-22)**

- **Status:** accepted. VIRTUAL (E-426); the parts with the image's own systemd on a btrfs, UNIT. Since 0.1.10.
- **Decided:** 2026-12-22, from edge case 5.8 ([release-criteria-0.9.md](release-criteria-0.9.md)).
- **Context:** at each start `systemd-journal-flush.service` lets the journal service move its files from memory to `/var/log/journal`. The service writes the new file
  through a memory mapping, and it does nothing else until the move is done. On a btrfs without a free block the kernel looks for room at each page's first
  write, also in a file that keeps its place (attribute C) and whose room is reserved (`btrfs_page_mkwrite`, seen in the kernel's stack 44 times in a row). When
  the new file could still be made and the disk was full a moment later, the move took more than seven minutes. The unit gave up after 90 seconds, and the login
  screen's services waited for the journal: 8 of 118 such starts had no login screen ([KI-235](known-issues.md)).
- **Decision:** `tgos-journal-room` runs before the move (`ExecCondition=`). With less than 64 MB free on a btrfs the unit is skipped, and the journal stays in memory
  for that start, as systemd itself leaves it when the new file cannot be made. The journal says so and names the command that moves the whole start's log to the
  disk once there is room: `sudo systemctl start systemd-journal-flush`. The next start with room moves its journal to the disk as always. Only the program's
  own exit code 75 skips the unit. systemd takes each code from 1 to 254 for a "no", so a program that is missing or broken would have cost every PC its log on the disk.
- **Rejected alternatives and why:**
  1. A shorter limit for the unit. The limit ends the program that asked, not the journal service, which goes on with the move.
  2. Delete old journals to make room. They may hold what explains the full disk, and TGOS deletes nothing of a person's PC unasked. systemd itself keeps what is there at a start.
  3. A reserve file that is deleted then. The room would go to whatever writes first.
  4. A change of btrfs. TGOS takes its kernel from the base. The finding belongs upstream.
- **Consequences:**
  - The system's log of a start with less than 64 MB free is gone after a restart, unless the person makes room and runs that command. Then `journalctl -b -1` shows an
    older start. Before, that was so only when the new file could not be made: with 14 and 50 MB free the move worked.
  - A program without any rights that fills the disk keeps the log of the next start off the disk. That was possible before too, but the disk had to be fuller.
    The audit log is written by `auditd` itself and does not depend on this. No verdict of TGOS reads the journal's files.
  - 64 MB are eight files of the size that the journal begins with. A disk that becomes full later in the start may still slow the journal down
    (**[UNTESTED]**).
  - btrfs may have room for data and none for its own records. `df` then says 0 as well, and the program calls that a full disk.
- **Evidence:** E-424, E-426, `tests/test_journal_room.py`, `the-login-screen-on-a-full-disk` in [lab/edge-cases.py](../lab/edge-cases.py).

### D-199

**0.9 needs everything that the project can test by itself, and testing has an end (2026-12-23)**

- **Status:** accepted.
- **Decided:** 2026-12-23. The list of 2026-12-22 asked for all of it before 1.0.
- **Context:** the list mixed two kinds of cases. Most can be tried in a VM or in a test. Others need a graphics card, a game, an account or PCs that the project does not have, and
  nobody is asked to run them; so 1.0 could not be reached by work. And nothing said when a VM has been tried enough: rare faults (KI-232, KI-235, KI-284) were found by hundreds of
  starts, and more starts can always be made.
- **Decision:**
  1. What can be tried well enough to judge it is required for **0.9**, the version after 0.1.10 ([release-criteria-0.9.md](release-criteria-0.9.md)). The rest stays for **1.0**
     ([release-criteria-1.0.md](release-criteria-1.0.md)), and 0.9 names it as not shown.
  2. "Well enough" is about the part that is TGOS's or the system's. Where a VM shows that part and only a real card or game shows the rest, the case is in both lists, each with its part.
     So four cases that were left out are in 0.9 now (1.9, 4.10, 5.6, 5.10).
  3. After the freeze there is one pass of everything on the version itself, with 200 restarts for the rare faults, and after a repair only what it touches
     ([When testing ends](release-criteria-0.9.md#when-testing-ends)). The seven days without a restart are measured once, before it.
  4. A fault that was seen once and does not come back within that does not hold the release, unless it can lose data, stop a PC from starting or let a security check pass wrongly.
- **Why 200 restarts:** none in 100 means, with 95 % confidence, that the fault comes in fewer than about 3 of 100; one that comes in 1 of 70 is still seen three times in
  four. Half of the 200 go into an update or right after one: KI-284 lost an update there, and ordinary restarts would not have shown it.
- **Rejected alternatives and why:**
  1. Everything stays required for 1.0, and versions before it promise nothing. Then no version says what it was tested for.
  2. The seven days without a restart again on the version itself. They would hold each candidate for a week; five hours with the same measurements show whether something grows faster.
  3. No limit for the rare faults. A fault in one of a thousand restarts needs about 3000 restarts to be ruled out, and there is always a rarer one.
- **Consequences:** 0.9 can be released with a rare fault that nobody has seen, or that was seen once and is written down. The verdict in a VM that hides itself (KI-42) and a verifier for the
  public (KI-31) are limits that 0.9 names. "Twelve hours at every prompt" (11.7) is twelve at the disk password and five at the others, because one job on GitHub's machines ends after
  355 minutes.
- **Evidence:** the counts are those of E-364, E-421, E-424 and the records of KI-284.

### D-200
**Games of every launcher are recognised by the store's id, then by their whole name; a Wine prefix is read when a launcher
names it (2026-12-22).**
- **Status:** accepted; 0.1.9. It extends [D-046](#d-046), whose rules for Heroic, legendary and the Windows pre-check stay.
- **Situation:** `tgos games` did not see Fortnite in the launcher that Epic names for Linux, nor any game from Lutris, GOG,
  Battle.net, EA or Ubisoft (KI-70). D-046 had left Wine prefixes out, because they can be anywhere and guessing them reads
  folders that the player did not point to. Many launchers know a game only by the name that the player or a script typed.
- **Decision:**
  1. Order of recognition: the store's id (`launcher_ids`: `epic`, `epic_namespace`, `gog`, `riot`, `ubisoft`; Steam's app id),
     then the whole name. Case, accents, spaces, punctuation and ™ do not count; every other letter, digit and word does, so
     "Rust Staging" and "skate 3" are not on the list. A game found by its name says "recognised by its name".
  2. A listed title of one word (Rust, Squad, Marathon) counts only when a store gave the name. Otherwise the game is shown apart:
     "A game on TGOS's list has this name, but so do other programs". itch games are never recognised by name.
  3. A prefix is read when Lutris, Bottles, Faugus Launcher or Heroic names it, when Steam made it for a shortcut, or when it is
     in the default place of wine, umu or Faugus. The disk is not searched, and the prefix of a Steam game is not read.
  4. What Lutris or Heroic imported from a Windows launcher counts as gone when that launcher's own list, wholly read, does not
     have it. When the list does not say enough, the importing program's word counts.
  5. Programs that may be anything (added by hand in Bottles, as a Steam shortcut, or named only in Windows's list) are shown
     only when their name is a listed game's.
- **Why:** an id cannot be confused; a name can, and "Linux path open" under the wrong game would be a false statement.
- **Rejected alternatives:**
  1. Names that are only similar. They find more games, and wrong ones.
  2. Searching all folders for `drive_c`. It is slow on a large disk and reads what no launcher named.
  3. Asking the launchers (`legendary list-installed`, `lutris -l`, butler's service). That starts other programs, some of them
     with network access.
  4. Emulators. Their games have no anti-cheat.
- **Consequences:** new ids belong into `data/games/games.yaml` with their source; `bench/gen_game_matrix.py --check` refuses an
  id or a name that two titles have. The launchers' formats can change without notice; then a game is missing, or its file is
  named under "Could not read".
- **Evidence:** E-430, E-431, [record](../evidence/games/launchers-2026-12-22/README.md).

### D-201
**A launcher's database is read from a copy, all launchers together get a time limit, and Steam's games never wait for them
(2026-12-22).**
- **Status:** accepted; 0.1.9.
- **Situation:** Lutris and itch keep their games in SQLite databases, and the launcher may be writing to them. SQLite creates files
  beside a database in WAL mode even for reading, and can hold a lock that the launcher waits for. The files belong to the player,
  and a game or a script can write anything into them. The dashboard's window waits for the reading, at most 3 s.
- **Decision:** the database and its `-wal` or `-journal` are copied to a temporary folder, again when they changed meanwhile, and
  only the copy is opened. Only real tables are read, not views, which can hold a query without an end. YAML is read as plain text
  values. All launchers together get 1.5 s in the dashboard and 20 s in `tgos games`; what was not reached is named. The dashboard
  shows Steam's games alone when the others are late or fail. `tgos games --find` reads the libraries too, to say whether a game is
  installed. The output names no account: folders named after a person or an account are shown as `~` or `<name>`.
- **Why:** reading must not disturb a launcher, and one broken file must not cost the player the whole list.
- **Rejected alternatives:**
  1. SQLite's `immutable=1` on the original. It ignores the `-wal` file, where itch's newest games are, and may read a half-written
     page.
  2. SQLite's `mode=ro`. It needs the `-shm` file, and creates it when it can.
  3. No limit in the terminal. A disk that sleeps or a dead network share would look like a program that hangs.
- **Consequences:** a database over 64 MB is not read. The limit is checked between files and entries, so one blocked read can still
  hold the terminal command; the dashboard's thread then ends with its read.
- **Evidence:** E-430, [record](../evidence/games/launchers-2026-12-22/README.md), `tests/test_launchers.py`.

### D-205
**The image does not give KWin a protected share of the graphics card's memory until a test on a real card has shown what that does
(2026-12-22).**
- **Status:** done. The test ran on the same day (E-444), and [D-206](#d-206) follows from it.
- **Situation:** on the development PC the picture stood still twice because the kernel could not place it on the card (KI-82). Bazzite's
  base protects the memory of the program with the focus and of `app.slice`, but not of `session.slice`, where KWin and Xwayland run
  (KI-245). Since Linux 7.3 a game that fills the card may therefore push out the desktop's pictures before its own memory goes to the
  PC's. Whether that happened in the two cases is not known.
  *Corrected on 2026-12-22 (E-447):* in the second case the logs show 17 failed commits in 25 s, not a picture that stood still all the time.
- **Decision:** nothing is changed in the image. `bench/vramfull.py` compares `session.slice` without a share (as today) and with the whole
  card on a real, full card. A share is built in when that test shows fewer or shorter stalls and names the cost.
- **Why:** the rule of this project is no tuning without a measurement ([game-performance-measurement.md](game-performance-measurement.md#1-the-rule)).
  The reading explains why the picture can be pushed out, not how often it is. That the kernel does not wait for a busy game's memory is a
  second cause, and a share does not remove it.
- **Rejected alternatives:**
  1. A share of the whole card for `session.slice` now, as gnome-vram-booster does on GNOME. It probably helps, but it also keeps
     `plasmashell` on the card (363 MB on the development PC), which the game then lacks, and nobody has measured either side.
  2. A share of 1 GiB. By the kernel's arithmetic it protects KWin as well as the whole card does, as long as the group stays below it; its peak on
     the development PC was 1.07 GB (0.9997 GiB), so the number would be a guess.
  3. Switching the base's boost off. By the source this too would bring back how 7.2 behaved. But the game would lose its own protection
     against the programs in the background, which is what the boost is for.
  4. A program that warns when the card is nearly full. A full card is normal for a game that uses what it gets, so it would warn
     all the time, and the player can do little during a match.
  5. The parameters `ttm.pages_limit` and `amdgpu.gttsize`. They set how much of the PC's memory the card may use, not who keeps the card's own.
  6. A kernel with a changed amdgpu, or without 7.3's change. TGOS uses the base's signed kernel (D-002), and no patch for amdgpu has been written.
     *Since E-449 (2026-12-22)* there is one for the refused tearing flip (KI-247), not for the pin, and it was not tried on a card.
- **Consequences:** until D-206 is in a release, the picture can stand still again on a full card.
- **Evidence:** E-440 to E-444, [record](../evidence/fixes/vram-full/README.md), [notes for the kernel and the booster](upstream/amdgpu-pin-full-card.md).

### D-206
**The desktop gets the same right to the graphics card's memory as the games (2026-12-22).**
- **Status:** accepted.
- **Situation:** the test that [D-205](#d-205) asked for ran on the development PC's Radeon RX 9070 XT (E-444). With a program that fills the card, and
  today's settings, the kernel refused 153 to 280 pictures in each of five turns, and the picture stood still for 7 to 13 of 25 seconds, up to 1.0 s at a
  time. With the whole card as `dmem.low` of `session.slice`, it refused none in five turns, and the picture never stood still.
- **Decision:** the image runs `tgos-desktop-vram.service`, a user service, at each login. It waits until Bazzite's boost has protected `app.slice`, then
  writes each card's whole size into `session.slice/dmem.low`. At the logout it writes 0 again. It leaves a value alone that somebody else has set.
- **Why:** it removes the fault under the test's load, on the card on which the fault was seen. It is what
  [gnome-vram-booster](https://github.com/sachesi/gnome-vram-booster/blob/main/docs/usage.md) does on GNOME. `dmem.low` reserves nothing: it protects only what the desktop uses at that
  moment, and memory that must lie on the card may still push it out when nothing else is left ([tried](../evidence/fixes/vram-full/kernel-run/README.md#3-what-a-protected-desktop-can-cost-a-game-by-the-independent-reviewer-736-only) in a user-mode kernel).
- **The cost:** the filling program ran 8.8 % slower with the share, and its slowest hundredth of frames took longer (31 ms, not 24). A part of that may be card time that a desktop
  without stalls uses again. With a real game it was not measured. On a card with 4 or 8 GB the desktop's part (about 0.4 to 0.9 GB on the development PC, 4K, `plasmashell`
  included) is a larger share of the card, so the cost may be larger there. That was not measured either.
- **Rejected alternatives:**
  1. A share of a fixed size, 1 GiB for example. Nobody has measured one. The desktop's use is the limit anyway.
  2. A share for KWin's group alone. The kernel gives what KWin does not use of its parent's protection to the neighbours, so the parent needs one too, and `plasmashell` would be
     protected as well.
  3. A start before KWin. The booster itself starts at about the same time as KWin, and no game runs in the first second of a session.
  4. A changed `dmemcg-booster` in the image. The change is one line ([notes](upstream/amdgpu-pin-full-card.md)), but TGOS would have to build and keep a Rust program of the base.
     If the project takes the change, TGOS's service normally finds the value set and does nothing.
  5. Switching the boost off, and the others of D-205.
- **Consequences:** a full card no longer costs the desktop its pictures. amdgpu's second fault (it does not wait for a busy game's memory) stays, but has no occasion while nothing is pushed
  out. The way to switch the service off for one user is `systemctl --user stop tgos-desktop-vram.service`, then `systemctl --user mask tgos-desktop-vram.service`; `mask --now` leaves the value behind.
- **Evidence:** E-444, E-445, [record](../evidence/fixes/vram-full/README.md#5-the-run-on-the-development-pc-e-444-physical), `tests/test_desktop_vram.py`.
  E-446 ([record](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md), PHYSICAL, on 0.1.8, mostly with tearing): with the whole card as `dmem.low` of `session.slice` the kernel's trace shows no buffer of any size that was
  moved from the card to the PC's memory, in 7 of 7 traced turns. Without it, pictures of KWin were moved off the card in 8 of 8. With tearing on, KWin logged no "Invalid argument" in six turns with the share. That alone proves
  little, because five of the six tearing turns without it had none either. The filler got about 400 MiB less of the card with the share.
  In the one refusal of E-446, without the share, the last push came from another program in `app.slice`: it brought a buffer back onto a card that the test's balloon had filled, and a picture of the unprotected desktop had to go
  (a reading of the raw trace made on the PC, [readings](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); the trace is not published). This fits KI-245. It adds nothing to the turns with the share.
  The limits of E-446: the test wrote the value by hand, each hold lasted about 4 s, one 1 s, the desktop asked for no new memory in it, and a buffer that is thrown away makes no such event in the trace.
  Not seen yet: the installed service at a real login, a full card with it on, and a real game.

### D-207
**On the development PC the heavy test of a full graphics card is not repeated while other work runs there; the test with tearing uses a gentle filler (2026-12-22).**
- **Status:** accepted. The gentle test ran on 2026-12-22, after this was written (E-446): one turn by hand, then the whole plan twice. The first run ended by itself after 9 turns, the second was ended by an alarm in its turn 6 of 9.
- **Situation:** the reading of E-447 says why KWin's pictures are refused with "Invalid argument" when a game uses tearing (KI-247). Only a full card with a tearing window can show whether that is so. The test that
  filled the card in the night, `bench/vramfull.py run` (E-444), also hit the programs that happened to be open: 10 graphics resets of KWin with the trial, and another program's graphics process crashed 6 times. Everyday programs and
  other work of the project run on the same PC.
- **Decision:** `vramfull.py run` is not started there while other work depends on running programs. The test with tearing fills the card with discardable buffers from a program that never submits work to the card. It runs in a slice of its own,
  beside `app.slice` and not in it ([its tools](../evidence/fixes/vram-full/tearing/README.md)).
- **Why:**
  - A program that submits nothing holds no lock during a submission, so it does not cause the refusals of KI-248 itself (read and UNIT, E-448). Discardable buffers are dropped when they have to go, and need no room in the PC's memory.
  - In `app.slice` the filler would be a neighbour of the PC's other programs, and they have no protection of their own against a neighbour (KI-249). Seen from another slice, `app.slice` has the whole card as its `dmem.low`
    and hands it down. `session.slice` has 0, so the desktop stands to the filler as it does to a game today. This is read in the kernel's source.
- **Rejected alternatives:**
  1. The heavy test again, with a tearing window. It is closer to a game, but its harm to other programs is known.
  2. No test. The explanation would stay read only, and the patch for the kernel (E-449) without any sign from a card.
  3. The filler in `app.slice`, as in E-444. It would push the PC's other programs off the card.
- **Consequences:** the filler is not a game. It stands for "a protected program has filled the card" and for nothing more: not for a busy game's locks, so not for the failed pins and refused submissions of KI-82.
  *Since E-446 (PHYSICAL):*
  - **Other programs were left alone, as far as the files can show.** After each of the two runs all 9 programs that held graphics buffers still ran with the same process id. `kwin_wayland` and `Xwayland` kept theirs in all 16 turns. No refused
    submission, failed pin, graphics reset or core dump was counted. In no traced turn did `app.slice`'s part of the card fall by more than 22 MiB from the turn's first sample. The files do not show how a program drew, or who
    owned the smaller buffers that left the card in the turns without a share for the desktop.
  - **The alarm that ended the second run was most likely false.** `app.slice` fell by exactly the same 28 MiB in an earlier turn when the card had room, and the trace has no move off the card in the turn with the alarm.
  - **The plan reaches the refusal seldom:** in 1 of 6 tearing turns without a share for the desktop. The other five were NOT REACHED, which is not "no refusal". For the same reason two steps never began: more pressure after a first
    refusal, and the kernel's debug lines during one. So the test says nothing about refusals that repeat under lasting pressure.
  - The PC ran the tools of commit `480e0558`. Later changes to them are **[UNTESTED]** on the PC, and a changed filler needs a review before it runs there.
- **What would change it:** the heavy test is allowed at a time when nothing else runs on the PC, or a second PC with a Radeon.
- **Evidence:** E-446 ([record](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md)), E-444, E-447, E-448, [the run of the night](../evidence/fixes/vram-full/README.md#5-the-run-on-the-development-pc-e-444-physical), [readings](../evidence/physical/ki-82-readings-2026-12-22.md#4-which-group-had-a-right-to-the-card).

### D-208
**TGOS leaves KWin's screen tearing on and prepares no change for KWin (2026-12-22).**
- **Status:** accepted. Checked again after the test with tearing ([D-207](#d-207), E-446): what would change it did not come, so it stays as it is.
- **Situation:** with tearing, amdgpu refuses a picture that was pushed off the card (KI-247; read when this was decided, seen once on a card since, E-446). KWin 6.8.4 allows tearing by default, for a fullscreen window that has the focus and asks for it. When the kernel refuses the real
  flip, KWin drops the frame and does not send it again without tearing. Its fallback to a flip without tearing works only in the test before the next frame.
- **Decision:** the image keeps KWin's default, and no change for KWin is written. [D-206](#d-206) is what TGOS does against KI-247.
- **Why:**
  - D-206 keeps the desktop's pictures on the card, and the refusal needs a picture that is not there. In E-444 no picture was refused in the five turns with the share (PHYSICAL, without tearing).
    In E-446 no buffer was moved off the card in the 7 traced turns with it, 5 of them with tearing (PHYSICAL).
  - Tearing is a player's choice: it shortens the delay, and a game has to ask for it.
  - The fault is the kernel's, and a patch for it is prepared ([draft](upstream/amdgpu-async-flip-full-card.md)).
  - KWin takes no text that an AI wrote ([rules](upstream/README.md#what-each-project-says-about-ai)), so a person would have to write and defend, by hand, a change that was not asked for. KWin's development version has moved the fallbacks since 6.8.4, so a change
    would have to be made and tried there, not on the version in the image.
- **Rejected alternatives:**
  1. `AllowTearing` off by default. By the reading it avoids "Invalid argument", but every player would lose tearing for a fault that D-206 takes the occasion from. The failed pins of KI-82 would remain without D-206.
  2. A change for KWin that sends a refused tearing frame again without tearing. By the reading it would save the frame if the picture can be brought back at that moment, and not on a card where the pin fails.
  3. A patched KWin in the image. TGOS would have to rebuild KWin for every update of the base.
- **Consequences:** a player whose card is full can still meet KI-247 until D-206 is in a release, and wherever D-206 does not hold, for example when somebody else has set `session.slice`'s value.
- **What would change it:** "Invalid argument" with tearing on although the desktop has its share, in the test or in play.
- **Evidence:** E-444, E-447, E-449, [readings](../evidence/physical/ki-82-readings-2026-12-22.md).
  E-446 ([record](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md), PHYSICAL): with the desktop's share and tearing on, KWin logged no "Invalid argument" in six turns, and the window tore while the card was full. Without the share one of six turns had a refusal.
  There KWin fell back as read: two pictures without tearing, then tearing again, 93 ms after the refusal.
  The raw trace, read on the PC ([readings](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); not published), has the order: a refused commit, twice a refused test and at once a test without tearing that passed, then two commits without tearing. Not tried: the installed service, a real game, and a full card for longer than about 4 s with the share.

### D-210
**An update that did not get into the boot menu is told at the login, on the Updates page and in `status`, with the reason (2026-12-22).**
- **Status:** accepted; 0.1.9.
- **Situation:** ostree writes a loaded version into the boot menu at the very end of the shutdown. When that fails, for example because `/boot`
  or the disk is full, the PC starts the version it had. The next daily update loads the same version again and ends successfully, the next
  shutdown fails again, and so on every day. TGOS said "last run ended successfully" and "Nothing is loaded for the next start"
  (KI-250). A PC could stay on an old version for months, and nobody would know.
- **Decision:** `tgos-failed-updates record`, which runs at every healthy start, asks ostree's own unit for it: `ostree-boot-complete.service` fails at
  the first start after such a shutdown and names the reason in the journal. The note for the desktop gets the kind `not_written` and the
  reason in plain words. The login notice, the dashboard's page Updates and `ujust tgos-updates status` read that note, so they tell it from the healthy
  start on until the next one. Nothing is told when another version runs than at the last healthy start, or when ostree's error is one of its clearing up:
  then the boot menu was written, and the update runs.
  When something else is to be told at the same start (the way back from a failed update), the notice tells that, and the page and `status` tell both.
- **Why:** the daily update cannot see the failure, because it happens after the update has ended. ostree's unit is the only place where the reason is
  kept, and it clears the mark when it has told it once.
- **Rejected alternatives:**
  1. Making room in `/boot` automatically. ostree already removes the oldest version by itself when that helps. What is left are versions that somebody pinned
     and files that TGOS does not know.
  2. Refusing to load the update when `/boot` has too little room. How much is needed is known only when the new boot files are there, and ostree's own clearing up
     comes later.
  3. greenboot's trigger as the sign (`never_written`). It is also there after a power cut in the shutdown, which the next daily update repairs by itself.
- **Consequences:** nothing is told, and only the journal knows, when no reason is left: after a power cut before the writing (the next daily update loads the
  version again), when `/boot` has no room even for ostree's mark, and when the first start after it does not pass greenboot's check (ostree tells
  its reason once). When `/boot` or the disk has little room, the one with less of it is named; the C library's words for "no space" are known in the
  system's language too.
- **Evidence:** E-450, [record](../evidence/update-recovery-edges/README.md), `tests/test_update_not_written.py`.

### D-211
**The help screen for the kernel's key opens by itself also while an update is pending: it is GRUB's second fallback, after the other version
(2026-12-22).**
- **Status:** accepted; 0.1.9.
- **Situation:** when a PC does not trust the TGOS kernel's key, GRUB opens the entry `tgos-enroll-key` by itself, and it says what to do. TGOS's block
  in `custom.cfg` set it as `fallback` only when nothing else was set. While an update waits for its first good start, greenboot has set
  `fallback=1`, the other version. A BIOS update that forgets the keys and a loaded TGOS update can arrive with the same restart. Then GRUB
  tried both versions, said "Failed to boot both default and fallback entries." and stayed in the menu without a word of help (KI-251).
- **Decision:** when `fallback` is greenboot's `1`, the block makes it `1 tgos-enroll-key`. GRUB tries the entries one after the other.
- **Why:** the other version keeps its turn first. A new version whose kernel this PC cannot start, while the old one's is trusted, still starts
  the old one (KI-115).
- **Rejected alternatives:**
  1. The help screen before the other version. It would hold up every PC whose update brings a kernel that does not start, although the
     version before works.
  2. Adding the entry to any `fallback` that is set. An owner's own `fallback` can be a title with spaces, and GRUB would then find neither.
  3. Leaving it to the entry's title in the menu, as before. A person who has just seen "bad shim signature" twice does not look at the last line.
- **Consequences:** an ordinary start measures the same commands as before. A start with an update pending measures `[ 1 = 1 ]` and `set fallback=1
  tgos-enroll-key` in PCR 8, and no check changes its result for that (`test_the_new_lines_change_no_verdict`). With a `fallback` of the person's own the
  entry does not open by itself, as before.
- **Not solved:** the starts without the key are counted as starts of the update. After four of them the PC runs the version before once the key is enrolled, and updates
  skip the new version, "did not finish starting here", until a newer one comes or `sudo bootc upgrade` loads it. The count cannot tell why a kernel did not start,
  because no program of TGOS ran.
- **Evidence:** E-451, [record](../evidence/update-recovery-edges/README.md): the real GRUB before and after (VIRTUAL).

### D-212
**greenboot's line for the login is kept in memory, so that a full disk does not end the start-up check before it began (2026-12-22).**
- **Status:** accepted; 0.1.9.
- **Situation:** the first thing that greenboot's health check does is to write "Greenboot healthcheck is in progress" into
  `/etc/motd.d/boot-status`, which a login on a terminal shows. When that fails, greenboot ends with the error and runs no check
  ([source](../evidence/fixes/boot-counting/sources/v0.16.6-main.rs)). On a disk without a free block it always fails, although the PC works. Such a start never passes, so GRUB's
  count of starts (D-176) goes on. After four of them the PC runs the version before, although nothing is wrong with the one that ran (KI-252).
- **Decision:** a rule for systemd-tmpfiles makes `/etc/motd.d/boot-status` a link to `/run/motd.d/boot-status`. greenboot writes through the
  link into memory. `pam_motd` follows links and shows a name that is in both folders once, so the login looks as before.
- **Why:** a full disk is the PC's state and not the version's fault, and the version before would have the same full disk. The line is about this start
  only, so memory is the right place for it.
- **Rejected alternatives:**
  1. `BindPaths=/run/motd.d:/etc/motd.d` for greenboot's unit. It needs no free block even the first time, but when systemd cannot make the
     mount, the check does not start at all.
  2. A file that keeps some room free and is removed when the disk is full. btrfs may need room to remove a file, and the room is gone after the first time.
  3. A changed greenboot. The change is two lines ([draft](upstream/greenboot-full-disk.md)), but TGOS would have to build a part of the base itself. When greenboot has it,
     the rule can go; `tests/test_greenboot_motd.py` names the lines.
- **Consequences:** the link is made at a start with room. A PC whose disk is already full at its first start of 0.1.9 gets it at the first start after room was made. The build stops
  when greenboot's program no longer has that path or nothing makes `/run/motd.d`.
- **Evidence:** E-454, [record](../evidence/update-recovery-edges/README.md), `tests/test_greenboot_motd.py`.

### D-213
**An update that is loaded in a start whose check did not run gets a count of its own when the running version has one (2026-12-22).**
- **Status:** accepted; 0.1.9. It amends [D-112](#d-112) and [D-176](#d-176).
- **Situation:** `arm` counted an update's first starts only when greenboot's check had passed in the very start that loaded it (D-112). Since D-176 the
  running version's own next starts are counted from its last passing check on, and that count goes on through starts without a check. An update that was
  loaded in such a start therefore began with what was left of it: three starts, two, or one. Its end brought the PC back, but it named the running version, so
  the update was not listed as failed. The login said only that the older of the two runs, which can also be a person's choice in the boot menu. The next daily update loaded the
  update again, every day (KI-253).
- **Decision:** when the count in GRUB's environment is the running version's (`tgos_counted=running:…`), `arm` starts the update's count, whether the check has
  passed in this start or not.
- **Why:** such a count is written only after a check that passed. So the running version did work here, and the reason of D-112 not to count (a PC on which the check never ends would
  be kept on an old version for good, without a word) does not apply: that PC has no such count, or this count takes it back anyway.
- **Rejected alternatives:**
  1. Giving the ended count to the update afterwards, in `settle`. It cannot tell how many starts the update had: with one left, it had a single one.
  2. Counting always. D-112's reason stands where no start of the running version ever passed.
- **Consequences:** a locked update (D-086) in such a start changes nothing: the running version's count goes on.
- **Evidence:** E-454, `tests/test_edge_recovery.py` (every number of starts without a check, four kinds of updates, power cuts at each write of the restart), and the
  image's real programs ([record](../evidence/update-recovery-edges/README.md)).

### D-214
**A protected start requires fs-verity only for a deployment that carries a mark: `tgos-verity-migrate` has seen every file of it with fs-verity (2026-12-22).**
- **Status:** accepted; 0.1.9. It amends [D-115](#d-115). Reviewed in the security audit and in the release review (PR 249).
- **Situation:** `tgos-pin-config` required fs-verity as soon as the deployment's composefs image, `.ostree.cfs`, had it. D-115 took that as the sign that the
  migration had finished, because `ostree admin post-copy` gives it to the images last. But the migration begins with ostree's setting
  (`ex-integrity.fsverity = maybe`), and from then on ostree writes the image of every new deployment with fs-verity. An update that was loaded while the walk still ran,
  or after a restart had stopped it, shares most of its files with the version before, and those had none yet. Its protected start required fs-verity for them, no
  program could be opened, and the start ended in a panic or a frozen systemd. GRUB went back to the version before, and the update was listed as failed (KI-254).
- **Decision:**
  1. The mark is the sticky bit (mode 1000) of the deployment's own `.ostree.cfs`, which has no other meaning on a file. fs-verity protects a file's content and lets its mode
     change. The mark goes with the file, so it cannot be left over for another deployment, and the initramfs reads it with the shell's `[ -k ]`, without another program.
  2. `tgos-verity-migrate` sets it only for a deployment that was there before a walk began which then saw every object of the repository with fs-verity, when the image has it too,
     and after `syncfs`. ostree writes a deployment's image after its files are in the repository, so such a walk has seen them all. A file that was open for writing, a directory
     that could not be read or a walk that ended early leaves everything unmarked until the next run.
  3. `tgos-pin-config` requires fs-verity only with lsattr's `V` and the mark. Without the mark the start goes on without fs-verity, is measured as `composefs`, and K-11 shows the
     deployment as not pinned.
  4. The program is done only when every deployment is marked: the running one, the one before and a loaded one. It used to look at the running one only, by ostree's link, which leads to
     another deployment once a way back has changed the order of the boot menu in the same start (VIRTUAL, E-455). `tgos-verity-migrate.path` starts it when an update is loaded
     (`/run/ostree/staged-deployment`), so that the update's first start is pinned. A deployment that comes during a walk gets another walk in the same run, five at most.
- **Why this weakens nothing:** the mark is not evidence and is not measured. `tgos-measure-deployment` still reads what was mounted. A mark that root sets by hand can only stop a start; one
  that root takes away gives a start that is measured as not pinned, as removing ostree's setting always did.
- *Later (E-508):* the program ends only between two files, and systemd waits for it up to 15 minutes ([KI-284](known-issues.md)): a kill in the middle of a file can make the whole btrfs read-only. Two other ways were
  rejected. Without `maybe`, only this program would switch fs-verity on, and no killed `bootc` could do the same harm ([KI-285](known-issues.md)); but then the files of an update have none until the walk is done, and more first starts are not pinned.
  Without `post-copy`, the program would do the images of the deployments itself and ostree's lock would not be held; that is a larger change than a release candidate should take.
- *Later ([D-320](#d-320)):* for 0.9 both of these ways were taken. The point about `post-copy` under Consequences is gone with it, and the one about a damaged file holds on every disk, not only on a full one.
- **Rejected alternatives:**
  1. One file for the whole system that says "the migration has finished" (the first plan). It would be stale for a deployment that came from a program with the old setting
     (the security audit's review).
  2. Setting `maybe` only after the walk. Files that ostree writes during the walk would have no fs-verity, and post-copy would have to do them under the sysroot lock.
  3. Looking at a deployment's files in the initramfs. There are about 200,000, before the first program of the system runs.
  4. No updates while the walk runs. A restart in the middle would still leave the setting without the files.
- **Consequences:**
  - A PC whose files got fs-verity from an earlier `dev` build, and a new installation, start once more without the pin, until the timer has set the mark two minutes after a start.
  - When the PC restarts before an update has its mark, the update's first start works and is not pinned. The same holds when an update is loaded in the moment in which
    a run of the program ends: systemd does not start a service that still runs. The timer marks it after that start.
  - A run reads the state of every object once more for each update, at idle priority.
  - When post-copy says that all is well but gives the image of a deployment that does not run no fs-verity, each start walks and runs post-copy again. The note that prevents this
    (review RP-3) covers the running deployment only. It has not been seen.
  - A person who has ostree delete and fetch damaged files again (`ostree fsck --delete`, then a pull) on a disk that is full at that moment can get a file without fs-verity into
    a marked deployment; a protected start then cannot read that file. The next update's walk repairs it, and General mode does not require fs-verity (the security audit's review; THEORETICAL).
- **Evidence:** E-455 (VIRTUAL, before and with the change), [record](../evidence/fixes/verity-mark/README.md); `tests/test_verity_migrate.py` (200 random histories of updates, removals and restarts during the walk),
  `tests/test_pin_initrd_scripts.py`.

### D-215

**TGOS baseline 1: a fixed, numbered set of criteria that every signed result judges (2026-12-22)**

- **Status:** accepted and built (0.1.9; E-470, UNIT). Not seen on a PC or in a lab VM.
- **Context:** the anti-cheat trust gap's rank 5 ([anti-cheat-trust-gap.md](anti-cheat-trust-gap.md#ranked-engineering-work))
  and the research report's part B ([research-report.md §4.6](research-report.md#46-proposed-integration-architectures))
  ask for "a fixed criteria set ('TGOS baseline vN') with a yes/no answer and the list of missing items", so that a
  vendor or a publisher that is not Epic can name what it requires. The signed verdict cannot be that: it says what Epic
  publishes for EAC v2 ([D-009](#d-009)), takes `n/a` and warnings, and grows when TGOS counts a new check (K-6, PM-2,
  K-10). A relying party could already ask for single checks (`--require-pass`, [D-128](#d-128)), but no list had a name
  that keeps its meaning from release to release.
- **Decision:**
  1. `src/tgos/policy/baseline.py` defines numbered baselines. A released version never changes: it names the same
     checks, and the same states that meet them, in every later release, and a stronger posture is a new version. The
     tests pin version 1 (`tests/test_baseline.py`).
  2. Baseline 1 has 19 criteria: the 15 checks of the EAC v2 verdict and SB-4 (shim's SBAT revocation level), IO-2
     (strict IOTLB invalidation), K-8 (no measured word that turns address-space randomisation off) and PM-1 (the
     measured Protected Gaming Mode entry). Each must be in the result once and **pass**, on a basis the TPM binds
     (`measured`, `tpm`, `measured+attester-reported`). The exceptions are named: TPM-1 may warn, which is a virtual TPM,
     and then the state is `met_on_virtual_tpm`, never `met`; SB-2 may warn about a device's option ROM or SPDM
     authentication, which verified a device and not the boot chain; K-6 may warn about words that cannot weaken the
     start; PM-2's pass is the attester's word in every remote result, as in the verdict. SB-1 must have read the
     platform key for its test-key check (PKfail, [D-117](#d-117)).
  3. Baseline 1 also has four reports: MB-3, K-7 and CPU-1 must not be `fail`, and VIRT-1 must not warn or fail on the
     attester's word (the attester says it runs under a hypervisor). Only the attester can report these, so they never
     pass remotely, but a report can add a failure ([D-023](#d-023)); absent or `unknown` does not count against the
     baseline.
  4. The verifier signs `verdicts.tgos_baseline_v1` next to the verdict: `name`, `version`, `state` (`met`,
     `met_on_virtual_tpm`, `not_met`), `missing` (the check ids that keep it from `met`), `reasons`, `criteria`,
     `reports` and `note`. A later version is a key of its own (`tgos_baseline_v2`). The verdict, `hardware_trust` and
     the exit codes stay as they were.
  5. `tgos verify-result --require-baseline N` needs the signed state `met`, the signed version N as an integer, and
     `hardware_trust` `physical`, and it judges the signed checks itself with its own definition of N, so a verifier that
     signs `met` over checks that do not meet it is refused. A number that this `tgos` does not know is unusable input
     (exit 2). `tgos attest` prints one line per baseline.
- **Why:** each exception and each added check rests on what the check already says. A warning in SB-1 is a platform
  key that anyone can sign with; in IO-2 it is lazy invalidation; in PM-1 a General-mode start; in SB-4 an old SBAT
  level. With PM-1 and K-10 the baseline can only be met on the protected entry of a kernel and initrd that a TGOS
  release published. The reports are the attester's own failures: before review RB-1 the verifier signed `met` while
  its own MB-3 said the running command line is not the measured one.
- **Left out of version 1, and why:**
  - K-11 (the deployment), K-12 (kernel modules), K-13 (the posture word) and SB-5 (GRUB's fixes): shown and not
    counted ([D-121](#d-121), [D-133](#d-133), [D-180](#d-180), [D-183](#d-183)); every TGOS PC fails or warns on them
    today. A version 2 can add them once they count.
  - K-9: it warns also when a value is not reported, and on a protected start every value it reads is a measured
    sysctl, whose change PM-2 already fails on.
  - The other checks that are shown only (TPM firmware, BIOS age, Microsoft's 2023 certificates, dbx): warnings by
    [D-047](#d-047), [D-048](#d-048), [D-080](#d-080) and [D-081](#d-081).
- **Rejected alternatives:**
  1. "No check of the result fails": its meaning would change whenever a release adds a check, so a version would not
     stay the same.
  2. A baseline that `tgos status` judges locally: the local checks rest on other bases (`runtime`), so the same start
     would meet a baseline locally and not remotely. Only a verifier's signed result judges one.
  3. Recomputing in `tgos verify-result` only, with nothing signed: a relying party that reads the JSON itself would have
     no signed answer, and the verifier's operator could not see what it said.
- **Consequences:**
  - What a check judges is not frozen (review RB-5): its lists and limits (the lowest SBAT level, the known keys, the
    weakening words, the published releases) follow the verifier's version and may grow stricter. A check is never made
    weaker without a decision record ([security-invariants.md](security-invariants.md)).
  - A result of a verifier from before 0.1.9 has no baseline, and `--require-baseline` refuses it.
  - An agent that reports no Protected Gaming Mode enforcement (older than 0.1.2) can get `met` in the verdict and never
    the baseline, since PM-2 is `n/a` then.
  - Not an anti-cheat decision. No vendor has said it accepts baseline 1 or any other.
- **Evidence:** E-470, [record](../evidence/baseline/e470/README.md), `tests/test_baseline.py`; review RB-1 to RB-10 in the
  record.

### D-216

**Version 2 of the initrd's posture word names the devices of identity groups, and K-13 exempts an AMD APU's GPU as IO-1
does (2026-12-22)**

- **Status:** accepted and built (E-471, UNIT). A lab VM's protected start measured version 2 (VIRTUAL, [E-475](../evidence/posture/e475/README.md)), without an `identity` group; no PC has. K-13 stays shown
  and not counted ([D-180](#d-180)). The exemption has not met a real AMD APU on Linux 7.4 **[UNTESTED]**, and whether
  its GPU driver has registered the card when the initrd reads the state, or within the wait below, is not known
  **[UNTESTED]**: where it has not, K-13 says `unknown` on that PC.
- **Context:** from Linux 7.4 (commit `bf5bdfd1f8d4`, `quirks_force_identity_mapping()`), the AMD IOMMU driver puts the
  GPU in an APU into an `identity` domain whatever `amd_iommu=force_isolation` says. IO-1 exempts exactly that group from
  the agent's report (`RuntimeState.amd_apu_igpu_identity_groups`, review policy-8 and DV-R08). Version 1 of the word
  counted groups by type and named no device, so K-13 would have failed every PC with an AMD APU from 7.4 on, and a
  test kept every released kernel before 7.4 ([KI-210](known-issues.md)). Linux 7.4 was at rc7 on 2026-12-22, so a base
  with it can come in weeks.
- **Decision:**
  - `tgos-measure-deployment` measures `tgos-posture:v2`: version 1's fields, then `kernel=` (`/proc/sys/kernel/osrelease`),
    `mem_encrypt=` (1 when the first `flags` line of `/proc/cpuinfo` holds the word `sme` or `sev`, IO-1's CPU flags) and
    `identity=`: the devices of each identity group, groups separated by `,` and a group's devices by `+`. Each device is
    `vendor.class.bridge.iommu.removable.driver.drm`, read as the agent reads them (`collectors.iommu_group_identity`):
    the vendor and the class in four hex digits, the vendor of the PCI device above it or `root`, `ivhd`/`dmar`/`-` for
    the IOMMU unit, `f`/`r`/`u`/`-` for the `removable` file, the bound driver or `-`, and `1` when the device has a `drm`
    directory.
  - The script writes `?` for more than two devices in identity groups, a count over 9999, a list of security modules over
    96 characters (version 1 allowed 200) and a kernel release over 48, so that the word stays under the 512 characters
    that the verifier reads of a PCR 11 word, whatever the PC has (`tests/test_posture.py` builds the longest word).
  - The verifier reads both versions. A version 2 word whose devices do not fit its count of identity groups is not
    read. A version 1 word keeps its reading: an identity group fails.
  - K-13 exempts an identity group when every device in it has the shape that IO-1 accepts (vendor `1002`, class
    `0300` or `0380`, not behind an ATI bridge, behind an AMD-Vi unit, not removable), its driver is `amdgpu` or `radeon`,
    and it has registered a card (`drm` 1). The exemption applies on kernels from 7.4 on, or without
    `amd_iommu=force_isolation` on the measured line, and not with memory encryption (the word's `mem_encrypt` 1, or
    `mem_encrypt=` other than `off` on the measured line), as in IO-1. K-13 reads `force_isolation` and `mem_encrypt=` from
    the measured command line.
  - A group with the APU's shape whose driver is missing or has not registered a card yet is `unknown`, not `fail` and not
    exempt. Where such a device is in an identity group, the script waits for its card before it reads the state, at most
    five seconds (`GPU_WAIT`, review RV471-2); every other PC reads at once. A device with no driver at all counts as
    waiting, so on Linux 7.4 and later an APU's PC that starts with `nomodeset`, or whose `amdgpu` refuses the GPU or is
    missing, waits the full five seconds at every protected start, and K-13 says `unknown` (the release review).
    Linux 7.3 translates the APU's GPU under `amd_iommu=force_isolation` (KI-210), so the script does not wait there.
    An unread kernel release or unread encryption flags leave K-13 `unknown` where the exemption could apply. With more
    identity devices than the word names, one group is `unknown` and the others fail: a PC has one integrated GPU, and a
    PC with passthrough in effect must still fail, as in IO-1 and version 1 (review RV471-1). Memory encryption and another driver (for example `vfio-pci`) rule
    the exemption out first, whatever else is unread (review RV471-4).
- **Why the card, when IO-1 needs only the driver:** the initrd reads the state once, possibly while the GPU driver is
  still probing. The driver link stands from the start of a probe (`drivers/base/dd.c` `really_probe()` adds it, then
  probes, and removes it when the probe fails), so a device that only claims to be AMD's GPU, such as a DMA card in an
  internal slot, has `driver=amdgpu` for a moment. A registered card shows that the probe went through. The agent reads
  later, after probing has ended.
- **Rejected alternatives and why:**
  1. Exempt an identity group by its shape alone. A DMA card in an internal slot can report vendor `1002` and class
     `0300`; it cannot pass the GPU driver's initialisation (IO-1's reason for the driver).
  2. Wait in the initrd on every start until the GPU drivers have finished, or not wait at all. The first costs every PC
     the wait; the second would leave most APU PCs `unknown` if amdgpu is still probing then. The script waits only where
     an AMD display device in an identity group has no card yet, and at most five seconds; where the initramfs has no GPU
     driver, such a PC loses those five seconds at every start.
  3. Raise the verifier's word limit from 512 characters. A verifier with the old limit refuses a log with a longer word
     or keeps the word's digest without its text (`eventlog/systemd_log.py`). The limits keep version 2 under 512.
  4. A second word for the devices. K-11 accepts the posture word in one place; a second word needs a second place, and
     a verifier from before E-471 would fail K-11 on it.
  5. Take the kernel release from K-10's boot-files entry. The word is self-contained, and the kernel says its own
     release.
- **Consequences:**
  - The posture word, and with it the TGOS initramfs's digest, changes. The next release's `boot-files.json` entry comes
    from that release's build, as always.
  - A verifier from E-377 to E-470 reads a version 2 word as one it cannot read: K-13 `unknown`, K-11 unchanged (it accepts
    any `tgos-posture:` word in its place).
  - The word now names devices of identity groups: on a healthy PC none, on an AMD APU with Linux 7.4 one (its GPU). The
    vendor, class and driver of a GPU are not personal data, but they add to what a verifier learns about the PC.
  - KI-210's test now allows a released kernel from 7.4 on, as long as the initrd measures version 2.
  - On an AMD APU PC with Linux 7.4 whose GPU driver is slow, a protected start can take up to five seconds longer.
- **Not solved:** an Intel or other GPU that a future kernel puts into an identity domain; the word names it, and K-13
  fails it. A device that appears later is still not covered (D-180).
- *Later (E-476, [D-219](#d-219)):* K-2 to K-5, IO-1 and IO-2 take a version 2 word's states; K-13 stays shown.
- **Evidence:** E-471, [record](../evidence/posture/e471/README.md), `tests/test_posture.py` (section 4, and the same
  decision as IO-1 on the same `/sys`), `tests/test_pin_initrd_scripts.py`; review RV471-1 to RV471-6 in the record.

### D-217

**The boot loader is updated where db lacks Microsoft UEFI CA 2023, when the update changes no file that the firmware checks (2026-12-22)**

- **Status:** accepted and built (0.1.9; E-472, UNIT). In a VM whose db lacks the certificate it brought a newer GRUB (E-419, VIRTUAL). **[UNTESTED]** on a PC.
- **Context:** bootupd 0.3.2 refuses every `bootupctl update` while Secure Boot is on and the firmware's db lacks Microsoft UEFI
  CA 2023, because a new shim that only that certificate signed would not start there
  ([source](../evidence/boot-loaders/e381/bootupd-0.3.2-update-gate.txt)). Since 2026-06-26 Microsoft signs new shims only with
  that certificate ([D-080](#d-080)), so the fear is real for a new shim. But the check refuses the whole update, and the update
  is mostly GRUB: Fedora's GRUB 2.12-84.fc45 has 16 security fixes and comes with the same shim, 16.1-7 ([D-183](#d-183); no TGOS image carries it yet, *later:* 0.1.9 does not either, [D-225](#d-225)). On such a
  PC GRUB never reaches the EFI partition, `bootloader-update.service` fails at every start, and SB-5 warns for good
  ([KI-260](known-issues.md)). Of the files bootupd writes (TGOS 0.1.8's update: shim, its fallback program and MokManager, each
  for x64 and ia32, two CSV files and GRUB; [list](../evidence/boot-loaders/e472/tgos-0.1.8/efi-payload.txt)), the firmware
  checks the shim alone, as `EFI/BOOT/BOOTX64.EFI` and `EFI/fedora/shimx64.efi`. shim checks GRUB, the fallback program and
  MokManager against its own certificates, which the 2023 question does not touch.
- **Decision:** `bootloader-update.service` runs `/usr/libexec/tgos/tgos-boot-loader-update` in place of `bootupctl update`
  (drop-in `30-tgos-update.conf`, which sorts before the base's `migrate-static-grub-config.conf`, so that the base's second
  command still runs after it). The program passes bootupd's own `--skip-ms-2023-cert-check` only when all of these hold:
  - a FAT file system is mounted at `/boot/efi` (then bootupd writes there and nowhere else: `ESP_MOUNTS` in `src/efi.rs`), and
    `bootupctl update --help` names the option;
  - bootupd's state (`/boot/bootupd-state.json`, `installed.EFI.filetree.children`) can be read, and the update brings every path
    it tracks, so that bootupd removes none (it removes each tracked path that the update lacks, in any folder:
    `filetree.rs`, `diff_impl`; review RB472-1);
  - the update (`/usr/lib/efi`) is laid out as `<component>/<version>/EFI/<folder>/<file>`, with plain files only, one
    version of each component, and no file brought twice;
  - every file of the update, except a GRUB program of the component `grub2` (`grub*.efi` whose name holds neither `shim` nor
    `boot`), is on the EFI partition already at its place, byte for byte (`cmp`), upper and lower case taken as the same;
  - each GRUB program that the update replaces is on the EFI partition with the SHA-512 that bootupd's state records for it: a
    GRUB put there by hand, which an owner's own key may let the firmware start directly, is not replaced (review RB472-7);
  - no file named `shim*.efi` or `boot*.efi` is on the EFI partition in a folder of the update that the update does not bring
    (bootupd might remove it, and the firmware might start that one);
  - `find` listed the whole update.

  In every other case it runs `bootupctl update` as before, and bootupd decides. The image build fails when the base's unit no
  longer runs `bootupctl update` alone, when a drop-in before TGOS's adds a command (TGOS's empty `ExecStart=` would drop it), when
  one after it empties `ExecStart=` again, when `bootupctl update` lacks the option, or when a tool the program needs is missing. SB-5 now reads the measured db's certificates (by their exact bytes, as D-080 counts them, and as bootupd compares
  them) and, where Secure Boot is on and db lacks the certificate, says why `bootupctl update` refuses, what still updates GRUB,
  and how the certificate gets into db. SB-5 stays shown and not counted.
- **Why this is safe:** a file that the update writes with the bytes it already has cannot make the firmware refuse what it
  accepts today. The rule compares the bytes, not an Authenticode digest: the digest leaves out the signatures, and two shims
  with the same code but different signatures (one under 2011 and 2023, one under 2023 alone) have the same digest. The check
  also does not change what the firmware or shim verify, and it does not touch Secure Boot, the TPM or any measurement.
- **Alternatives rejected:**
  - Always pass `--skip-ms-2023-cert-check`: a future shim signed only under the 2023 certificate would then make such a PC
    stop starting (bootupd's reason for the check).
  - Check the new shim's signatures against db (does one of them chain to a certificate in db?): that is what the firmware does,
    and some firmware reads only the first signature of a file. Building Authenticode signature checks into the boot loader update
    is much more code to get right than a byte comparison, for a case (a new shim) that the certificate itself settles. Kept as a
    follow-up.
  - Compare the new shim's Authenticode digest with the shim that started this PC (PCR 4): the digest does not cover the
    signatures (above).
  - Update GRUB by hand outside bootupd (copy `grubx64.efi`): bootupd's state file would no longer match the partition, and its
    next update would act on a wrong picture.
  - Leave it to the user (`sudo bootupctl update --skip-ms-2023-cert-check`): advice to skip a safety check without a way to see
    whether it is safe.
- **Consequences:**
  - On such a PC a GRUB-only update now reaches the EFI partition at the next start. A new shim is still refused there, and the
    GRUB of that update with it, until db holds the certificate.
  - It relies on a FAT file system mounted at `/boot/efi` at that time (`WantsMountsFor=/boot/efi`). Where there is none, nothing
    changes: bootupd refuses as before. With `/boot/efi` mounted, bootupd writes there for each EFI partition it finds, so the
    partition compared is the one written.
  - SB-5's advice names the version that carries this decision; older TGOS versions and other systems keep bootupd's refusal.
  - It does not settle KI-211 (a GRUB that a later SBAT level revokes): bootupd's check does not look at that either.
  - bootupd's own static GRUB config migration (`bootupctl migrate-static-grub-config`, which the base's
    `migrate-static-grub-config.conf` runs in the same unit after the update) had never run on such a PC, since the update before
    it failed at every start. With this decision it runs at the first start of the version that carries it. In a VM whose db lacks
    the certificate it finds TGOS's own installation on the fixed menu already and changes nothing; the image's GRUB is on the
    EFI partition, and the next protected start passes K-10 (E-419, VIRTUAL, [output](../evidence/edge-cases-1.0/vm/a-firmware-without-the-2023-certificate.txt)).
    On an install still on the menu that `grub2-mkconfig` wrote, bootupd's update itself stops, with or without this decision
    ([KI-233](known-issues.md)): GRUB stays old there and the menu is not moved, while starts, the count (D-176) and K-10 stay as
    they are (E-420, VIRTUAL, [output](../evidence/edge-cases-1.0/vm/an-old-boot-menu-and-the-2011-certificates.txt)).
- **Evidence:** E-472, [record](../evidence/boot-loaders/e472/README.md), `tests/test_boot_loader_update.py`; review RB472-1 to
  RB472-10 in the record.

### D-218

**TGOS's evidence goes to other verifiers as the files of tpm2-tools, checked by a tool without TGOS's code; a withheld firmware event keeps an empty header (2026-12-22)**

- **Status:** accepted and built (E-473, UNIT). Checked on the eight genuine lab vectors (made in lab VMs with swtpm, so
  VIRTUAL by origin) and on the bundle of the real agent with a software TPM. Run once in a lab VM's TGOS on that
  PC's own evidence, with tpm2-tools 5.8 (VIRTUAL, [E-475](../evidence/posture/e475/README.md)). No vendor has used it.
- **Context:** the protocol said that another verifier can appraise the standard parts of TGOS's evidence (the quote, the
  TCG log, IMA's list, the EK certificate), but that the JSON around them is TGOS's own: "another verifier needs a
  converter; none has been written or tested" ([protocol §13](attestation-protocol.md#13-how-a-commercial-vendor-could-consume-or-replace-this)).
  Rank 5 of the [trust gap](anti-cheat-trust-gap.md#ranked-engineering-work) asks for evidence that any vendor can check.
  Writing that converter and checking its files with tpm2-tools found a fault: `tpm2_eventlog` (tpm2-tools 5.6) refused
  every firmware log that the agent sends since [D-181](#d-181) (on `dev`, unreleased). A boot variable's event without
  data is shorter than the header of UEFI_VARIABLE_DATA ("size is insufficient for UEFI variable data"), and the tool
  stops at the first such event. Firmware blobs, image load events and an H-CRTM event without its text, which D-181
  withholds when a firmware puts them into PCR 1, 3, 5 or 6, stop it too.
- **Decision:**
  1. `tools/evidence-files.py` writes a `tgos-evidence/1` bundle as the files of tpm2-tools: `ak.pub`, `ek.pub`,
     `quote.msg`, `quote.sig`, `quote.pcrs` (the layout of `tpm2_quote -o`), `eventlog.bin` and `ima.bin`; the EK
     certificate as DER and PEM; PCR 11's records and the attester's own facts as JSON; `SHA256SUMS` and a README. It reads
     the bundle as the verifier does (`Evidence.from_json`) and refuses a quote over other PCRs, a missing or extra PCR
     value, and a UEFI variable name that the agent never sends, so no file name comes from the attester.
  2. `tools/check-evidence-files.py` checks such a folder with `tpm2_checkquote`, `tpm2_eventlog`, `tpm2_print` and
     `openssl`, and imports no code of TGOS. It checks that the attestation key's public area claims a restricted signing
     key, that the quote's `qualifiedSigner` is that key under the EK in `ek.pub`, that the signed quote selects the
     sha256 PCRs 0-15 (read by the tool itself), the quote's signature and nonce, that the PCR values hash to the signed
     digest, the firmware log's replay of PCR 0-9 and 14, IMA's replay (PCR 10 only, at least one entry bound) and
     `boot_aggregate`, PCR 11's records, that the EK certificate names the key in `ek.pub`, and, given the TPM makers'
     roots, its chain to those roots alone. It reads each file once, refuses links, FIFOs, devices and files over its
     limit, needs every file that `SHA256SUMS` lists and no other, and runs the programs on copies in a new private
     folder. A part that is missing fails; the chain is skipped only when no roots are given. Exit code 0 all passed, 1 a
     check failed, 2 it could not run, 3 nothing failed but the freshness was not checked (`--nonce-unknown`). Since E-474
     it also checks each firmware event's data against its digest (see the consequences).
  3. The agent sends a withheld event with the smallest data of its type that tpm2-tools reads (`tcg.WITHHELD_DATA`): a
     boot variable as an empty UEFI_VARIABLE_DATA (32 zero bytes: no GUID, no name, no data, which no firmware measures), a
     firmware blob as base 0 and length 0, an image load event without a device path, and an H-CRTM event as its fixed
     text `HCRTM`. Nothing of the PC is in them. `check_event_data` binds none of these types to its digest, so MB-2 and
     every check read the log as before (`tests/test_firmware_log_privacy.py`).
- **Why:** the agent makes these files with tpm2-tools itself (`tpm2_createak`, `tpm2_quote`), so they are what it sends
  anyway; a vendor needs no TGOS code to read them. A checker that shares no code with TGOS's verifier can disagree with
  it, and it did.
- **Rejected alternatives and why:**
  1. A new wrapper format, such as an Entity Attestation Token or a conceptual message wrapper (IETF RATS drafts): no
     tool that a vendor runs reads them yet, and the parts inside would be the same bytes.
  2. A new version of `tgos-evidence/1`: every agent and verifier would have to change, and the bundle already carries
     these bytes.
  3. A checker built on TGOS's own parsers: it would agree with TGOS's verifier by construction and could not have found
     the fault above.
  4. Withheld events with their real length, filled with zeros as an image's device path is: the lengths of the boot
     entries would leave the PC, and they change seldom, so they could link results (D-184's aim).
  5. Replaying the log in the checker without `tpm2_eventlog`: a vendor's verifier built on tpm2-tools would still refuse
     TGOS's log.
- **Consequences:**
  - The checker shows that the files hold together, not that a TPM made the quote: a software key that signs a quote of
    its own making under a real EK's name passes every check, also with the right roots (seen in the review, RE-6). Only
    a credential activation in the vendor's own session ties the key to the EK's TPM
    ([protocol §4](attestation-protocol.md#4-agent-between-the-round-trips)). Its last line says so. Without the nonce it
    says that freshness was not checked.
  - `tpm2_checkquote` before tpm2-tools 5.7 takes the PCR numbers from `quote.pcrs`, not from the signed quote
    ([CVE-2024-29039](https://nvd.nist.gov/vuln/detail/CVE-2024-29039)). A vendor that runs 5.6 alone (Ubuntu 24.04's
    version) accepts a genuine TPM's quote of other PCRs labelled as PCRs 0-9; the review showed it with swtpm (RE-1).
    The checker reads the selection itself, and the folder's README says to. TGOS's own verifier labels the values by the
    signed selection (`tpm/quote.py`).
  - Later (E-474): the checker also reads the firmware log itself, beside `tpm2_eventlog`, and binds the data of each
    event whose digest covers it (separators, actions, Secure Boot variables and keys, GRUB's commands and command lines)
    with the rules of `check_event_data`. It fails a Secure Boot variable or a PCR 8 event that no digest covers (an
    event's type is not in its digest), a Spec ID event that gives an algorithm another digest size than its own, and
    events for PCRs that no TPM has; it does not count events for PCRs the quote does not bind. The review showed why the
    second reader matters: with a declared SM3 size of 2048 bytes, `tpm2_eventlog` read a forged SecureBoot value from the
    same event whose real data the digests cover (RD-1, VIRTUAL). TGOS's own parser refuses such a log. The data of a
    loaded image and the data the agent withholds (D-181) stay unchecked: no digest covers them.
  - `tpm2_eventlog` still warns that the GPT event's digest does not match its data, because the data is withheld, and goes on.
  - The firmware log's other PCRs (11, 12, 13) are not compared with the quote: programs after the boot loader extend them.
  - An agent on `dev` from PR 224 to this change sends logs that `tpm2_eventlog` refuses; TGOS's verifier reads both.
  - No vendor has said that it will read these files.
- **Evidence:** E-473, [record](../evidence/attestation/e473/README.md), `tests/test_evidence_files.py`,
  `tests/test_firmware_log_privacy.py`; the independent review RE-1 to RE-9 in the record.

### D-219

**The state that the initrd measured decides the checks that ask for it: K-2 to K-5, IO-1 and IO-2 (2026-12-22)**

- **Status:** accepted and built (E-476, UNIT; in a VM E-477, VIRTUAL), for the version after 0.1.10. It needs a
  word of version 2 ([D-216](#d-216)) from an initrd that `boot-files.json` marks `pins_deployment`, and no release's
  initrd is marked. *Amended on 2026-12-23 by [D-331](#d-331) (E-641):* the mark `records_state` is enough, and the initrds of
  0.1.9 and 0.1.10 have it.
- **Context:** a remote pass of IO-1 or K-5 proved what the measured command line asked for. Whether the kernel did it
  came from the attester's report, which root writes (KI-30, [D-023](#d-023)). K-2, K-3 and K-4 rest on the line alone. So
  a PC whose IOMMU was off, with a report that says it was on, passed IO-1. Since [D-180](#d-180) the published initrd
  measures the states themselves into PCR 11, after [D-129](#d-129)'s check and before any program of the installed
  system runs. K-13 showed them and nothing else read them. D-180 left the use of the word as proof to a decision of its
  own, after a start had measured it. Lab VMs have (VIRTUAL): version 1 in E-377, version 2 in E-475.
- **Decision:**
  1. `count_measured_state()` in `checks.py` runs at the end of the evaluation. It acts only where K-13 read a word of
     version 2, K-10 still passes and K-6 passes or warns. Nothing changes anywhere else: older initrds, version 1, a word
     in the wrong place, a PCR 11 that the quote does not cover, a log that does not replay.
  2. **A measured state that contradicts a check fails it**, locally and remotely, whatever the attester reports, and the
     check says so. Then the basis is `measured`. The states: no lockdown (K-3), no lockdown and unenforced signatures
     (K-2), kexec not disabled (K-4), no BPF LSM (K-5), no IOMMU, IOMMUs without a group, or an `identity` group that is
     not an AMD APU's GPU (IO-1). A group that flushes lazily (`DMA-FQ`) gives IO-2 its own warning: IO-1 asks for
     translation, and EAC v2 does not name `iommu.strict`.
  3. **A measured state that meets a check takes the attester's report out of a remote pass.** The basis becomes
     `measured` instead of `measured+attester-reported`, and the check no longer says that the state is not proven.
  4. **It never turns a fail, a warning or an unknown into a pass.** The measured command line must still ask for the
     state, and a failure that the attester reports still counts.
  5. A state that the word leaves open decides nothing: a field read as `?`, lockdown `confidentiality` for K-3 (which
     asks for `integrity`), a device without a group or an unknown kind of group for IO-1, a deployment word that does not
     show D-129's lock for IO-1 and IO-2.
  6. IO-1's pass says what the word cannot cover: devices that appear after the initrd looked.
  7. A handheld that the verifier's own policy exempts from the IOMMU rule stays exempted, and the text names the
     measured state.
  8. K-13 itself is still shown and not counted. It also fails on things that no counted check asks for.
- **Why this does not break [D-023](#d-023):** the word is not a report. It is a measurement made by a program whose digest
  K-10 found in a release's list, at a point where nothing of the installed system has run. D-023 stands for everything the
  attester reports.
- **Rejected alternatives and why:**
  1. Count K-13 in the verdict. A device without a group or a lazily flushing one would then refuse a PC that meets every
     requirement Epic publishes, and the player would read one failed row for five different causes.
  2. Let the measured state alone give a pass, without the request on the command line. The line is what the firmware's
     and GRUB's log proves for every start, and a kernel default can change with an update.
  3. Read version 1 too. It names no device of an `identity` group, so an AMD APU on Linux 7.4 would fail ([D-216](#d-216)).
  4. Fail IO-1 on lazy flushing. The device is still translated; TGOS baseline 1 asks for IO-2 and so refuses it.
  5. Decide while the rows are made. The rules at the end of `evaluate()` can still take K-10 back (an unbound log, a
     broken seal), and PCR 11 proves nothing without K-10 (review RS476-1).
- **Consequences:**
  - A root that starts an older published kernel and initrd, which measure version 1 or nothing, still passes IO-1 and
    K-5 on its report, with the basis `measured+attester-reported`. A relying party closes this by reading the basis or
    with `tgos verify-result --require-min-release` (review RS476-9). TGOS baseline 1 accepts both bases
    ([D-215](#d-215)) and does not change; a baseline 2 can ask for `measured`.
  - A PC where the state in the initrd differs from the state later can lose a `met`: another driver holds an APU's GPU
    in the initrd, or an IOMMU whose groups appear later. The review built both by hand and knows no PC that does
    either.
  - What it does not cover stays with the report: devices that appear later, a device that gives a false class to hide
    without a group ([D-180](#d-180)), and K-8's `randomize_va_space`.
- **Evidence:** E-476, [record](../evidence/posture/e476/README.md), `tests/test_measured_state.py`; the independent
  review RS476-1 to RS476-10 in the record. E-477, [record](../evidence/posture/e477/README.md) (VIRTUAL): a VM without an
  IOMMU whose report says that it has one gets `met_on_virtual_tpm` from 0.1.9's verifier and fails IO-1 with this change.

### D-220

**TGOS's image keeps programs from making the kernel load `tls` and four protocols, until a kernel with the fixes comes (2026-12-22)**

- **Status:** accepted and built (E-478). VIRTUAL, in a VM with a developer build and in one with 0.1.8; **[UNTESTED]** on a PC. The exploit was not run.
- **Context:** Kernel 7.3.6, in 0.1.8 and in 0.1.9's base, has CVE-2026-145930 ("Dirty Wrap") in the module `tls`: a program without root can change the cached
  contents of a file that it can only read, and so become root. The kernel project fixed it in 7.3.9 on 2026-12-14, and a program that uses it
  [has been public](https://openwall.com/lists/oss-security/2026/12/16/7) since 2026-12-16. The pinned base's `tls.ko` lacks the fix, the newer base's has it
  ([compared](../evidence/fixes/closed-modules/README.md#the-pinned-kernel-has-the-flaw)). A program without root cannot ask for `tls` itself. But it can ask for a network bond
  in a network namespace of its own; the kernel then loads `bonding`, and `tls` with it. The change logs from 7.3.7 to 7.3.9 also name flaws in SCTP, RDS, RxRPC and PF_KEY
  that a program without root can reach, and any program can make the kernel load these modules ([KI-261](known-issues.md)).
- **Decision:**
  1. Two files in `/usr/lib/modprobe.d` name `bonding` and `tls`, and `sctp`, `sctp_diag`, `rds`, `rxrpc`, `kafs` and `af_key`, in `blacklist` lines. Such a line takes a module's
     aliases away, and the kernel asks by alias. Root still loads a module by its name.
  2. `image/build/modules-check.py` stops a build in which an alias that a program can use still brings one of them, alone or as another module's need. It reads the
     kernel's index and modprobe.d, and asks the image's own `modprobe` for every such alias.
  3. `tls.ko` of 7.3.6 is withdrawn in `data/reference/kernel-modules.json` ([D-134](#d-134)), so K-12 names it, with the CVE, where a protected start loaded it. K-12 stays shown and
     not counted.
  4. The file for `tls` goes away with the base that has kernel 7.3.9 ([roadmap, task 9](roadmap.md#9-a-newer-bazzite-base-for-0110)). The file for the protocols stays.
     *Later (E-480, the same day):* it stays as well ([D-221](#d-221)).
- **Rejected alternatives and why:**
  1. `install tls /bin/false`, the way out that the finder and the news give. It also stops the drivers of some network cards that need `tls` (`mlx5_core`, `cxgb4`, `csiostor`, `nfp`, `funeth`):
     a PC with such a card would have no network after the update, and could not get the next one.
  2. The base with kernel 7.3.9 in 0.1.9. It needs the kernel's tables, a comparison of the bases and the update runs again ([D-225](#d-225)). The way in can be closed today.
  3. No network namespaces for programs without root (`user.max_net_namespaces=0`). It would close more, but browsers, Flatpak and Steam's containers use them for their own sandboxes.
  4. `kernel.modules_disabled=1` after the start. A controller or a USB network card connected later would not work.
- **Consequences:**
  - A network bond stops working. The way back is an empty file `/etc/modprobe.d/tgos-closed-tls.conf`, and the flaw is then open again.
  - On a PC with one of the network cards above, the driver loads `tls` at the start. The flaw stays open there until the newer kernel.
  - A program that wants kernel TLS (`TCP_ULP`) gets an error, also with root, and does its own encryption. NFS over TLS does not work without the way back; the image has no program for it (`tlshd`).
  - AFS and IPsec programs that use PF_KEY need `sudo modprobe` first, or the way back.
  - Flaws in the built-in part of 7.3.6 stay open, and no file closes them, for example CVE-2026-143348 (IPv6 routes), CVE-2026-143292 (TCP) and CVE-2026-146036 (IPsec's
    packet marks), which the kernel project's records say a program without root reaches. So 0.1.10 is urgent.
  - The files prove nothing to a verifier. A remote verifier sees the kernel's version (K-10), and with K-12 which modules were loaded.
- **Evidence:** E-478, [record](../evidence/fixes/closed-modules/README.md), `tests/test_closed_modules.py`, the VM case `what-a-program-can-make-the-kernel-load`.

### D-221

**No program without root brings one of 89 rarely used modules into the kernel, and TLS and bonding stay closed with the fixed kernel too (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-480). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** [D-220](#d-220) closed eight modules because of one flaw with a public program. That flaw was not the first of its kind and will not be the last: any program can ask this
  kernel for 493 modules, and the kernel project published 11,679 records of flaws in 2026. A flaw in a module that is not in the kernel harms nobody. So the question is which modules a
  gaming PC does without ([the numbers and what each module is for](../evidence/fixes/closed-modules/wider/README.md)).
- **Decision:**
  1. `tgos-closed-protocols.conf` names 48 modules: protocols and tunnels of data centres, mobile networks, cars and radios, disks over a network, firewall helpers for H.323, SNMP, Amanda
     and SANE, and devices made for tests. `tgos-closed-traffic-control.conf` names 39 queues, filters, matches and actions.
  2. `tgos-closed-tls.conf` stays with kernel 7.3.9, which has the fix for "Dirty Wrap". `tls` had 23 records in 2026 and `bonding` 22. A program that can use kernel TLS goes on without it, and
     two network cards joined into one are rare on a PC for games.
  3. `dev.tty.ldisc_autoload=0`: a program without root has no line discipline of a serial port loaded either.
  4. A module goes on the list when no game, no service of the image and no ordinary use of a gaming PC is known to ask for it. The number of its flaws decides nothing alone:
     `qrtr` stays open because Wi-Fi 7 cards need it, `ib_core` because many names bring it and an RDMA card's parts would no longer load.
  5. `image/build/modules-check.py` holds the same names (with [D-223](#d-223), [D-224](#d-224) and [D-235](#d-235) 155) and stops a build in which an alias, a need of another module or a line in modules-load.d still brings one.
- **Rejected alternatives and why:**
  1. A list of what may be loaded instead of what may not. Every controller, card and file system that Bazzite supports would have to be on it, and one forgotten name breaks a PC.
  2. `install NAME /bin/false`. It also stops drivers that need the module (as in D-220), and root's own `modprobe`.
  3. A small service that loads `bonding` when a connection needs it, so that bonds keep working. Fedora lets every user at the PC add a connection for the whole system, so any program of theirs
     could ask that service, and the way to `tls` would be open again.
  4. Closing `sch_fq_pie` and `sch_dualpi2` too. The first version did. Players set them to lower the network's delay, and `net.core.default_qdisc` fails with a closed queue.
- **Consequences:**
  - Network bonds do not start. A few uncommon programs need one command first: Docker Swarm (`xt_ipvs`), python-can's periodic sending (`can_bcm`), MACsec networks, CAN tests with `vcan`,
    `nbd-client`, HFSC and other queues for traffic shaping. `sudo modprobe NAME` works until the next restart; a copy of the file in `/etc/modprobe.d` without the module's line works for good.
    A line in `/etc/modules-load.d` does not, because systemd obeys `blacklist` lines. *(Since [D-341](#d-341) a program without root needs both for a kind of socket or of network device, E-739.)*
  - The lists prove nothing to a verifier, as in D-220.
  - A new base can bring new modules. The build says when a closed one opens; it does not say which new ones should be closed. `tools/surface.py` in the record lists them again.
- **Evidence:** E-480, [record](../evidence/fixes/closed-modules/wider/README.md), `tests/test_closed_modules.py`, the VM case `what-a-program-can-make-the-kernel-load`.

### D-222

**Only root may use io_uring, and memory addresses are drawn from the largest range (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-481). VIRTUAL on the base with kernel 7.3.9, Steam's start and a Proton among it; **[UNTESTED]** on a PC.
- **Context:** After the modules ([D-221](#d-221)) come the parts of the kernel that are always there. `io_uring` is the one with the best ratio: 73 published flaws in two years, a public
  program of 2026 that uses it to exploit a flaw elsewhere, a switch in the kernel, and few programs found that need it ([record](../evidence/fixes/kernel-surface/README.md)).
- **Decision:**
  1. `kernel.io_uring_disabled = 1` in `/usr/lib/sysctl.d/60-tgos-io-uring.conf`, in every mode. Programs with `CAP_SYS_ADMIN` keep it, and so does a group that the player names in `kernel.io_uring_group`.
  2. `vm.mmap_rnd_bits = 32`, the kernel's maximum, in `60-tgos-address-layout.conf`. 32-bit programs keep the default.
  3. Each file names its way back: a file of the same name in `/etc/sysctl.d` with the kernel's own value. An empty file is not enough, because dracut copies the image's file into the
     initrd, which sets the value first (found in the review).
- **Rejected alternatives and why:**
  1. The value 2, which takes `io_uring` from root too. Services such as `qemu-ga` may use it, and root has other ways into the kernel.
  2. Only in Protected Gaming Mode. A flaw that gives a program root in General mode can change what the next protected start finds on the disk.
  3. `net.core.bpf_jit_harden=2`, no user namespaces, and `proc_mem.force_override`: the record says why each was left out. (Later: the value 1 of the first is set since [D-270](#d-270), after a measurement, and the third in Protected Gaming Mode since [D-347](#d-347).)
- **Consequences:**
  - A program that insists on `io_uring` fails. Known: Ghostty before 1.2.0, and a virtual machine whose disk is set to `io='io_uring'`. Programs in distrobox and toolbox lose it as well.
    SDL3, libuv and libev go on without it, and so do Steam's client and a Proton (seen); what a game brings itself is not known.
  - Test builds with the address sanitizer of an old compiler may not start.
  - A verifier does not see either setting.
- **Evidence:** E-481, [record](../evidence/fixes/kernel-surface/README.md), `tests/test_closed_modules.py`, the VM case `what-a-program-can-make-the-kernel-load`.

### D-223

**No program without root brings ESP, AH or IPComp (IPsec) into the kernel (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-482). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** [D-221](#d-221) left the modules of IPsec open for VPNs. Then the public programs of 2026 were compared with the list: two of them ("Dirty Frag", "Fragnesia") become root through `esp4` or `esp6`. The
  advice against them was to close these two and `rxrpc`, which [D-220](#d-220) had closed. The image has no program that uses IPsec ([record](../evidence/fixes/closed-modules/ipsec/README.md)).
- **Decision:** `tgos-closed-ipsec.conf` names 11 modules: ESP, AH and IPComp for IPv4 and IPv6, and the network devices that lead into IPsec. With the 89 of D-221 there are 100. A file of its own, so that
  whoever adds a VPN program for IPsec opens these and nothing else.
- **Rejected alternatives and why:**
  1. Only `esp4` and `esp6`. AH and IPComp have the same way in, and nobody uses them alone.
  2. Leave them open, because 7.3.9 has both fixes. The next flaw in the same place would find the door open again, and it costs the image nothing.
  3. Turn off `net/xfrm` itself. It is built in, and the kernel has no switch for it. So its rules and ESP inside TCP stay within reach of every program ([list](../evidence/fixes/closed-modules/ipsec/README.md#what-stays-open)).
- **Consequences:** a VPN program for IPsec that the player adds (strongSwan, libreswan, Check Point's) and Docker's encrypted networks need one empty file in `/etc/modprobe.d` ([how](when-something-goes-wrong.md#a-vpn-a-network-bond-an-old-disk-or-a-special-program-stopped-working)). WireGuard, OpenVPN,
  OpenConnect and Tailscale do not use these modules. The list proves nothing to a verifier.
- **Evidence:** E-482, [record](../evidence/fixes/closed-modules/ipsec/README.md), `tests/test_closed_modules.py`, the VM case `what-a-program-can-make-the-kernel-load`.

### D-224

**No program without root brings the firewall's rarely used parts into the kernel (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-483). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** [D-221](#d-221) left the firewall open as a whole. Each kind of rule is a module of its own, any program can ask for it in a network namespace of its own, and many kinds are made for servers and networks of providers.
- **Decision:** `tgos-closed-firewall.conf` names 42 modules, with which 142 are closed. What firewalld, Podman, Docker, virtual machines, Waydroid, VPN programs and common firewall scripts normally use stays open, and the
  [record](../evidence/fixes/closed-modules/firewall/README.md) names the exceptions and the parts that looked rare and are not. Five of the 42 the kernel asks for by their own names. They get a line `alias NAME NAME` as well, because a
  `blacklist` line stops only aliases, and the build's check insists on it. `lab/ask-for-modules.py` now asks for the firewall's parts too.
- **Rejected alternatives and why:**
  1. Close only the ones with records of flaws. The next flaw is as likely in a part without one, and closing a part that nobody uses costs nothing.
  2. Close the parts for bridges as well. `ebtables` and the filters of virtual networks need `nft_meta_bridge` for every rule that names a network card.
  3. Take the right to change networks from ordinary programs with SELinux. Podman's domain, among others, needs the right and every program may enter it, and Bubblewrap needs it for each Flatpak without network
     ([what was read](../evidence/fixes/closed-modules/firewall/README.md#another-way-that-was-looked-at-and-rejected)).
- **Consequences:** a rule with one of these parts fails, also when root sets it, and the rules that are applied together with it fail too, until the module is loaded by its name or its line is taken away
  ([how](when-something-goes-wrong.md#a-vpn-a-network-bond-an-old-disk-or-a-special-program-stopped-working)). `nf_tables` and `nf_conntrack`, the two parts of the firewall with the most records of flaws, stay within reach of every program.
- **Evidence:** E-483, [record](../evidence/fixes/closed-modules/firewall/README.md), `tests/test_closed_modules.py`, the VM case `what-a-program-can-make-the-kernel-load`.

### D-235

**The driver of CDEmu's virtual drives and 12 rare file systems stay out of the kernel (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-484). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** Bazzite loads the driver `vhba` at every start and lets every program of the person at the screen use it. It is made for CDEmu's virtual CD drives, which the image does not have, and a program can answer through it as any
  disk ([KI-263](known-issues.md)). The desktop's disk service mounts such a drive without a password. The build's check of udev rules had passed the rule. The kernel also loads a file system for every program that asks, and the one that
  a stick wants.
- **Decision:** `tgos-closed-virtual-drives.conf` closes `vhba`. `tgos-closed-file-systems.conf` closes `ntfs` (the kernel's second driver for Windows disks; the image opens none with it), `ocfs2`, `ocfs2_dlmfs`, `gfs2`, `dlm`, `nilfs2`, `hfs`,
  `minix`, `ufs`, `affs`, `befs` and `romfs`. With them 155 modules are closed. `image/build/udev-check.py` now looks for makers of disks as well,
  and `modules-check.py` for units and udev rules that load a closed module by its name.
- **Rejected alternatives and why:**
  1. Take the driver's file out of the image. The way back would be a new package instead of one empty file.
  2. Take only the udev rule away. The driver would still be loaded at every start for nobody.
  3. Close `hfsplus` and `jfs` too. People have disks that a Mac wrote, and JFS was common enough on Linux that an old data disk with it may stand in somebody's `/etc/fstab`.
  4. Stop SD cards from being mounted by themselves. That is how games on a card work in the Steam Deck's way of using the PC.
- **Consequences:** CDEmu needs one empty file and a restart ([how](when-something-goes-wrong.md#a-vpn-a-network-bond-an-old-disk-or-a-special-program-stopped-working)); a disk with a closed file system says "unknown filesystem type" until root loads the module.
  A line for such a disk in `/etc/fstab` without `nofail` keeps the PC from starting, and the PC goes back to the old version by itself after its failed starts ([D-112](#d-112)); the guide says what to do before the update. A crafted disk still
  reaches the kernel through a stick or a card in somebody's hand, and through the file systems that stay open.
- **Evidence:** E-484, [record](../evidence/fixes/closed-modules/disks/README.md), `tests/test_closed_modules.py`, `tests/test_base_checks.py`, the VM case `disks-that-a-person-or-a-program-brings`.

### D-236

**Only root asks systemd's image mounter (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-485). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** `systemd-mountfsd` mounts disk images for programs without root. It makes a disk of the program's file and lets the kernel read its partition table before it asks for the administrator's password.
  On TGOS SELinux refuses the service that disk, in 0.1.8 too, so this was seen only with SELinux switched off ([KI-264](known-issues.md), [what was read](../evidence/fixes/closed-modules/disks/README.md#systemds-image-mounter-ki-264)). Nothing that a player uses needs it. A later policy of Fedora's that lets the service
  do its work would open the way without a word.
- **Decision:** a drop-in gives its socket the mode 0600. An empty file of the same name in `/etc/systemd/system/systemd-mountfsd.socket.d` takes that back.
- **Rejected alternatives and why:**
  1. Switch the socket off. It stands in systemd's list of units that a preset switches on, so `systemctl preset-all` would bring it back without a word. The mode holds in both cases.
  2. A polkit rule that asks for the password at the first question. It would have to name each action, and a later version can bring a new one. The socket is the one door.
  3. Leave it to SELinux. It holds today, but by a gap in the policy and not by a decision about this service, and the second lock costs nothing.
  4. Close `systemd-nsresourced` too, which hands out ranges of user numbers. It reads no disk, and what it does for a program without root was not studied yet.
     *Later (E-540, the same day):* closed too, with seven others ([D-263](#d-263)).
- **Consequences:** `systemd-nspawn`, `systemd-vmspawn`, `importctl` and `systemd-dissect --mount` no longer work without root. With `sudo` they work as before.
- **Evidence:** E-485, [record](../evidence/fixes/closed-modules/disks/README.md), `tests/test_closed_modules.py`, the VM case `disks-that-a-person-or-a-program-brings`.

### D-237

**The mainboard's I2C and SMBus buses belong to root, until the PC's owner opens them or has OpenRGB (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-486). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** `openrgb-udev-rules` gives every I2C bus to every program of the person at the screen, and the kernel asks for nothing more. The memory modules' descriptions, voltage regulators and fan chips are on such buses, and a wrong write
  there can break a PC for good ([KI-265](known-issues.md), [record](../evidence/fixes/mainboard-bus/README.md)). OpenRGB is not in the image.
- **Decision:** `72-tgos-mainboard-bus.rules` takes the tag `uaccess` from these nodes, except on graphics cards, DisplayLink docks and USB devices (but not Intel's USB bridges inside laptops). The PC owner's file `/etc/tgos/programs-may-use-the-mainboard-bus` gives it back, and
  `ujust tgos-mainboard-bus on|off` writes and removes it. At the first start with this rule a service writes it by itself where it finds OpenRGB.
- **Rejected alternatives and why:**
  1. Leave it, because OpenRGB is popular. Most PCs do not have it, and the access goes to every program, a game's or a browser extension's helper too.
  2. Close it for everybody and only say so in the notes. The update would take the lights of people who use OpenRGB, and they would not know why.
  3. Give the buses to OpenRGB alone. The rights of a node know persons, not programs. A small root service that speaks for OpenRGB would do it, but OpenRGB does not work that way today.
  4. Take the access only for the bus with the memory modules. Which bus that is differs from board to board, and regulators and lighting chips are on the others.
  5. Remove the package `openrgb-udev-rules`. Its USB and hidraw rules serve hundreds of devices ([D-075](#d-075)).
- **Consequences:** whoever installs OpenRGB after that first start has to open the buses for memory modules and some mainboards. Whoever has it keeps the old state, for every program. A copy of OpenRGB in an uncommon place that was never
  started is not found.
- **Evidence:** E-486, [record](../evidence/fixes/mainboard-bus/README.md), `tests/test_mainboard_bus.py`, `tests/test_base_checks.py`, the VM case `the-mainboards-bus`.

### D-239

**An administrator's password before root opens USB devices, changes the firewall, or stops the daily update for a program (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-488). VIRTUAL for the whole PC, UNIT for the rules; **[UNTESTED]** on a PC.
- **Context:** the base's polkit files let programs without root have six things from root without a password that a program should not have: raw access to any USB device (0.1.8 does not have that helper), every change of the firewall, firmware without its maker's signature,
  everything that systemd can do to the daily update's units, an entry in systemd's list of machines, and the next start's entry in a boot menu that offers it ([KI-266](known-issues.md), [record](../evidence/fixes/ask-first/README.md)).
- **Decision:** `49-tgos-ask-first.rules` asks for an administrator's password first. Starting an update and waiting for its end stay free. The build stops at any yes in the base's polkit files that does not stand in `polkit-asks-nobody.txt` or in the
  check's list of rules files, by their text.
- **Rejected alternatives and why:**
  1. Remove the base's files. The one for `uupd` also lets the updater app start an update, and a file that is gone in one version comes back in the next without a word.
  2. Say no instead of asking. The PC's owner may want each of these.
  3. Take the setuid bit from the USB helper instead. A program that needs it would fail without saying why. ([D-231](#d-231), decided the same day beside this one, takes the bit as well: no program of the image needs the helper. The question stays as a second
     lock, for a base that brings the bit back.)
  4. Take over openSUSE's whole list. It would also ask for Wi-Fi hotspots, programs from Flathub and their updates, which a gaming PC's owner does every day.
  5. Ask for Thunderbolt devices too. A dock would need the password at its first use. Somebody has to plug the device in, and the IOMMU limits what it can reach (IO-1).
- **Consequences:** programs that talk to firewalld themselves ask for the password, as `firewall-config` and `firewall-cmd --add-port` did before; while they do, firewalld answers nobody else, up to a minute. A program can still move a
  connection to a more open zone of the firewall through NetworkManager, which needs no password for Wi-Fi's sake. A new base with a new yes stops the build until somebody has read it. A file in `/etc/polkit-1/rules.d` with a name that sorts before `49` takes
  any of it back.
- **Evidence:** E-488, [record](../evidence/fixes/ask-first/README.md), `tests/test_polkit_check.py`, the VM case `what-root-does-without-a-password`.

### D-240

**Waydroid's service of root waits until the PC's owner has set Waydroid up, and only root and `wheel` call `ratbagd` or change something at `cardwired` (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-489). VIRTUAL (10 of 10 checks in a VM; with 0.1.8 four of them fail); **[UNTESTED]** on a PC.
- **Context:** three services of root on the base's system bus answer every program of every account and ask nobody for a password. Waydroid's loads Android's images and builds a container from what the caller tells it, also on a PC on which
  nobody uses Android apps. `ratbagd` writes into a mouse what its buttons type. `cardwired` hides graphics cards from programs, for the whole PC ([KI-267](known-issues.md), [record](../evidence/fixes/open-services/README.md)).
- **Decision:** a drop-in lets Waydroid's service start only when `/var/lib/waydroid/waydroid.cfg` is there, which `ujust configure-waydroid` makes as root; Waydroid's menu entry says so where it is missing. TGOS replaces the bus files of
  `ratbagd` and `cardwired` as it does for `input-remapper` ([D-076](#d-076)); reading `cardwired`'s state stays open to all, because Bazzite's start of Steam does it. `dbus-check.py` stops a build in which programs may ask a name on the bus
  for more than reading and the name does not stand in `bus-answers.txt`.
- **Rejected alternatives and why:**
  1. Remove Waydroid. Its users are among those who want one PC for everything.
  2. Mask its service. `ujust configure-waydroid` would then fail, and its users would have to know the word "mask".
  3. Only root and `wheel` may call Waydroid's service. Every program of the person at the screen would still be let in, which is the case that matters here, and a second account could not use Android apps.
  4. A question from polkit. None of the services can ask one, and patches to them would be lost with every update of the base.
  5. Let the menu entry set Waydroid up itself. A click that loads a gigabyte and asks for the password says less than the command, and Bazzite's guide names the command.
- **Consequences:** Waydroid is set up in a terminal only. A second account needs `wheel` for Piper and for switching graphics cards. A new base with a new open service, or with another Waydroid, stops the build until somebody has read it.
  The NVIDIA edition has one name more, `nvidia.powerd.server`, which shares a laptop's power between processor and graphics card. NVIDIA's graphics driver calls it from inside each game, so it stays open; its code is not public, and only its strings and its manual were read.
- **Evidence:** E-489, [record](../evidence/fixes/open-services/README.md), `tests/test_open_services.py`, the VM case `services-of-root-that-ask-nobody`.

### D-241

**A small guard in the kernel leaves Android's driver `binder` to root and Waydroid (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-383). VIRTUAL; **[UNTESTED]** on a PC. *Later (E-542):* the unit and the program are called `tgos-kernel-guards` now and guard four more parts of the kernel ([D-264](#d-264)).
- **Context:** Fedora's kernel has the driver built in, and every program can reach it by mounting `binderfs` in a user namespace of its own. 26 CVE records name the driver since 2021. On a gaming PC only Waydroid needs it. It is no module, so
  the way of [D-220](#d-220) does not reach it ([KI-268](known-issues.md), [record](../evidence/fixes/android-driver/README.md)).
- **Decision:** `tgos-android-driver.service` puts a BPF LSM program of 11 instructions into the kernel at each start, before `systemd-logind`. It refuses `binderfs` in a user namespace other than the PC's own and nothing else. The program that does it
  is Python without further libraries, and reads the places it needs from the running kernel. When it fails, the unit is failed, the reason is in the journal and the PC starts as usual. A kernel that has the driver and lacks BPF LSM stops the
  build.
- **Rejected alternatives and why:**
  1. `initcall_blacklist=binder_init`. It ends Waydroid, and the policy reports the parameter in every mode, on verifiers that are already in use too.
  2. A rule in SELinux's policy. TGOS leaves the base's policy alone ([D-015](#d-015)), and a person's programs run unconfined.
  3. systemd's `RestrictFileSystems=`. It holds for a unit's own group of processes, not for the units inside a person's session.
  4. No user namespaces for programs. Flatpak, Steam's runtime and browsers need them.
  5. `libbpf` or `bpftool` with a compiled object. That needs a compiler in the build or a binary in the repository, for 11 instructions.
- **Consequences:** one more thing that runs as root at each start, for a moment. The guard is not measured and no check of a verifier looks at it, so nothing claims it to others. More file systems could be refused in the same place, each with a
  reason of its own.
- **Evidence:** E-383, [record](../evidence/fixes/android-driver/README.md), `tests/test_android_driver.py`, the VM case `androids-driver-and-programs`.

### D-242

**No program shares files with the other computers of a network by itself: Passim is off, and fwupd does not ask for it (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-384). VIRTUAL: with an open desktop and after fwupd's look for new lists nothing of the base waits for other computers but the two services that find names, and KDE Connect; **[UNTESTED]** on a PC.
- **Context:** the firewall's default zone lets everything in from port 1025 up. Passim answers there on port 27500 of every network. fwupd starts it by default to share its lists of firmware, and any program can start it by a call on the
  system bus ([KI-269](known-issues.md), [record](../evidence/fixes/open-ports/README.md)).
- **Decision:** the build sets `P2pPolicy=nothing` in `/etc/fwupd/fwupd.conf` and masks `passim.service`. A base that sets something for either of them itself stops the build.
- **Rejected alternatives and why:**
  1. `P2pPolicy=nothing` alone. Any program could still start the service.
  2. The mask alone. fwupd would try to reach the service at each look for new lists.
  3. Remove the package. fwupd is linked against its library, and the mask does the same without a change to the base's packages.
  4. A firewall that lets nothing in. Games that are played over the home network, Steam's Remote Play and KDE Connect would stop, each without saying why.
  5. Closing Avahi and KDE Connect too. People use both, and KDE Connect asks its owner before it trusts a device.
- **Consequences:** several PCs in one network each load fwupd's lists themselves.
- **Evidence:** E-384, [record](../evidence/fixes/open-ports/README.md), `tests/test_open_ports.py`, the VM case `what-another-computer-reaches`.

### D-243

**Protected Gaming Mode refuses `ryzen_smu`, a signed driver that hands root the processor's registers, by a measured word; nothing loads it by itself any more (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-385). VIRTUAL: refused in Protected Gaming Mode, for root too, and not loaded by itself in General Mode; **[UNTESTED]** on a PC with an AMD processor.
- **Context:** Bazzite loads its driver `ryzen_smu` at every start. Through it root reads and writes the registers of an AMD processor's internal network, which the lockdown refuses on the other ways that are known here. It has a
  signature that the kernel trusts, Universal Blue's, so neither `lockdown=integrity` nor `module.sig_enforce=1` keeps it out, and it does not ask the lockdown ([KI-212](known-issues.md), [record](../evidence/fixes/raw-hardware/README.md)).
- **Decision:**
  1. `data/protected-kargs.conf` gains `module_blacklist=ryzen_smu`. The kernel compares the name inside the signed file. The word is measured, and an update adds it to PCs that are installed already.
  2. `tgos-closed-hardware-access.conf` in `/usr/lib/modprobe.d` takes it from the start of General Mode too, as [D-235](#d-235) does with `vhba`.
  3. The kernel keeps only the last `module_blacklist=` of its line. So the image uses the word once, and other names would go into it with a comma. Bazzite's fix for the keyboard of Framework laptops with an Intel processor
     (`module_blacklist=hid_sensor_hub`) becomes `modprobe.blacklist=hid_sensor_hub` in the build; laptops that have the old word get the new one from Bazzite's own setup, with one more restart. K-6 notes a later word that takes a name away, and does
     not count it.
  4. K-12 withdraws the driver ([D-134](#d-134)) 30 days after the version with this change is out, and not before: versions up to 0.1.10 load it at every start.
- **Rejected alternatives and why:**
  1. Remove the file from the image. The kernel's modules are the base's, and a build that takes one out would have to make the lists of modules again. A person who needs it in General Mode would have no way back.
  2. The line in modprobe.d alone. It holds back everybody but root, and root is the one who matters in Protected Gaming Mode.
  3. Refuse the whole folder of Bazzite's own drivers in Protected Gaming Mode. Wheels, controllers and wireless cards need them there.
  4. Both names in one word on every PC. `hid_sensor_hub` drives the sensors that turn the screen of handhelds and convertibles.
  5. Count it in the verdict now. The word is missing on every PC with 0.1.8 to 0.1.10.
- **Consequences:** `ryzenadj` works in General Mode only, after `sudo modprobe ryzen_smu`. The next signed driver of this kind goes on the same word. Whoever adds a `module_blacklist=` of their own behind it lets the driver in again, on their
  own PC, and K-6 says so. A Framework laptop with an Intel processor restarts once more after the update.
- **Evidence:** E-385, [record](../evidence/fixes/raw-hardware/README.md), `tests/test_closed_modules.py`, `tests/test_update_kargs.py`, `tests/test_framework_keyboard.py`, the VM case `a-driver-that-hands-out-the-processor`.

### D-244

**`ptrace_scope=1` in General Mode too: a program attaches only to programs that it started (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-386). VIRTUAL: 14 of 14 checks; **[UNTESTED]** on a PC in General Mode.
- **Context:** [D-006](#d-006) set 1 for Protected Gaming Mode. In General Mode the 0 of Fedora's package `yama-ptrace-enable` stayed, which is made for debuggers. There every program of a person can read and change the memory of the person's other programs ([KI-213](known-issues.md),
  [record](../evidence/fixes/reading-other-programs/README.md)). 1 is the kernel's own default, and Fedora's since Fedora 45. Nothing in the base but debuggers and tools of that kind attaches to a program that it did not start.
- **Correction (2026-12-23, [KI-385](known-issues.md)):** 1 does not protect a program in a container with a user namespace of its own, and Steam starts most games in one. Every program of the same person still reads such a game. Protected Gaming Mode closes that with [D-345](#d-345); General Mode does not.
- **Decision:**
  1. `/usr/lib/sysctl.d/60-tgos-attach.conf` sets `kernel.yama.ptrace_scope = 1` in every mode. A file of the same name in `/etc/sysctl.d` with 0 gives Bazzite's value back in General Mode.
  2. In Protected Gaming Mode the measured value stays, also after TuneD has applied the PC owner's files again: `tgos-protected-sysctl` writes each value once with systemd's `-` and once without, for TuneD.
  3. `image/build/sysctl-check.py` stops a build in which a later file sets one of TGOS's kernel settings again.
- **Rejected alternatives and why:**
  1. 2 (only root attaches). It breaks Wine ([D-006](#d-006)).
  2. Leave General Mode as Bazzite has it. That is where unknown programs are tried out.
  3. Take the package `yama-ptrace-enable` out of the image. The value would be the same, but the next package that recommends it would bring it back without a word, and the PC's owner would have no file that says how to change it.
  4. SELinux's switch `deny_ptrace`. It also refuses a debugger the program that it started, and breaks more.
- **Consequences:** `gdb -p` and "attach" in an editor need `sudo` in both modes. Programs that read a running game (LibreSplit, tosu, Dolphin Memory Engine, Mumble's positional audio) need the PC owner's file in General Mode. A verifier does not see the setting in General Mode, where the verdict is `not_met` anyway.
- **Evidence:** E-386, [record](../evidence/fixes/reading-other-programs/README.md), `tests/test_closed_modules.py`, `tests/test_sysctl_check.py`, `tests/test_image_runtime.py`, the VM case `programs-that-read-each-other`.

### D-260

**Only root and the group `kvm` open the kernel's helpers for virtual machines, and no program makes the kernel load their sockets (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-387). VIRTUAL (16 of 16 checks in a VM), UNIT for the build's checks; **[UNTESTED]** with real virtual machines on a PC.
- **Context:** Every program can open a socket of the family `AF_VSOCK`, and `/dev/vhost-net` and `/dev/vhost-vsock`, and so make the kernel load their drivers, on a PC without any virtual machine ([KI-214](known-issues.md), [record](../evidence/fixes/virtual-machine-devices/README.md)). Three flaws in the
  sockets let an ordinary account become root in the last years. All three are repaired in every kernel that TGOS has released since 0.1.8. Two others, whose use to a program is not known here, are open in the kernel 7.3.9 of 0.1.10.
- **Decision:**
  1. `tgos-closed-vm-sockets.conf` closes `vsock_loopback`, `vmw_vsock_vmci_transport`, `hv_sock` and `vsock_diag`, in the way of [D-221](#d-221). An empty file of that name in `/etc/modprobe.d` opens them. *(Since [D-341](#d-341) that is not enough for a program without root: a second file has the start load them, E-739.)*
  2. `/dev/vhost-net` and `/dev/vhost-vsock` get mode 0660 and the group `kvm`, by a rule of udev and a line for systemd-tmpfiles in a file whose name comes last. The PC's owner opens them to an account by adding it to the group, with the commands of [the help page](when-something-goes-wrong.md). `image/build/udev-check.py` stops a build in
     which a file of the base gives them to anybody else, and `build.sh` tries the lines with the base's systemd-tmpfiles.
  3. `/dev/kvm` stays open to every program.
- **Rejected alternatives and why:**
  1. Close `/dev/kvm` too. GNOME Boxes, quickemu and Android's emulator use it without root, and people would see their virtual machines stop or crawl. The other two are for a few of them: one makes a network over a bridge faster, the other gives a machine a socket to the PC.
  2. Close `vhost_net` and `vhost_vsock` as modules. An owner's libvirt or QEMU may need them, and the group is the easier way back.
  3. Give the devices to the person at the screen (`uaccess`). Any program of that person could open them, and that is who this is about.
  4. Refuse the sockets with a guard in the kernel, as for Android's driver ([D-241](#d-241)). It would also hold while a virtual machine runs. It is one more program in the kernel, for the few PCs that run one.
- **Consequences:** Without the group, a virtual machine on a network bridge has a slower network, one that asks for `vhost` or for a socket by name does not start, and Windows in a rootless container (WinBoat) has a slower network. An OpenConnect VPN started by the desktop goes on without `vhost-net` and may be slower at high rates.
  After a virtual machine with a socket ran, the sockets are open to every program until the PC restarts. VMware's and Hyper-V's sockets are missing.
- **Evidence:** E-387, [record](../evidence/fixes/virtual-machine-devices/README.md), `tests/test_vm_devices.py`, `tests/test_closed_modules.py`, the VM case `what-programs-get-of-virtual-machines`.

### D-262

**On a Wi-Fi network without a password the firewall lets nobody in to games and programs (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-389). VIRTUAL (developer build); **[UNTESTED]** on a PC.
- **Context:** the firewall's usual zone, Fedora's `FedoraWorkstation`, lets every other computer in from port 1025 up, on every network. At home that is wanted: people host games, stream from one PC to another and pair their phone. In a hotel or a café the same ports are open to
  strangers ([KI-310](known-issues.md), [record](../evidence/fixes/open-wifi/README.md)). [D-242](#d-242) closed the one program of the base that answered them; what the PC's owner starts still does.
- **Decision:** a script of NetworkManager (`pre-up.d/90-tgos-open-wifi`) puts a Wi-Fi network that needs no password into firewalld's own zone `public`, before NetworkManager calls the network ready. "No password" means no key at all, or the newer encryption without one (OWE, "Enhanced
  Open"). It leaves alone: a network with a password, one that has a zone of its own in its settings, the PC as a hotspot, and a firewall whose usual zone the PC's owner has changed. The change is not written into the network's settings; NetworkManager keeps it for as long as the PC is connected, also when firewalld loads its settings again. The build stops when the base has another usual zone.
- **Rejected alternatives and why:**
  1. `public` as the usual zone everywhere, as Fedora Server and other distributions have it. Games hosted at home, Remote Play and KDE Connect would stop without saying why ([D-242](#d-242), point 4).
  2. Ask at each new network, as Windows does ("public or private"). People do not know what the question means, and a notice at the wrong moment is one more annoyance. A network without a password is the case where the answer is clear.
  3. Write the zone into the network's settings. Then the PC could not tell TGOS's choice from the PC owner's, and the zone would stay if TGOS changed its mind.
  4. Go by the Wi-Fi's name, or by a sign-in page (captive portal). Hotels with a password have such pages too, but the PC finds out only after it is connected, and the page's operator decides what the PC sees.
- **Consequences:** at a home whose Wi-Fi has no password, other devices do not find games and programs of the PC until the PC's owner sets the network's zone ([how](when-something-goes-wrong.md)). Connections that the PC makes itself, and so online games, are not touched. If the script fails, the
  network works with the usual zone, and the journal says why. A Wi-Fi with one password for all guests keeps the usual zone.
- **Later (E-725):** when `firewalld` gives no answer, because it starts again or is off for now, the script reads the usual zone in its file and tells NetworkManager all the same, which gives the zone out when `firewalld` is back. One moment stays: when the PC goes from such a network to another one on
  the same card while the script is still busy, the other one can get `public` until the next connection. Nothing is opened by that. A repair needs two more questions and a step back at each connection, and nobody has seen that NetworkManager lets the script go on then.
- **Evidence:** E-389, E-725, [record](../evidence/fixes/open-wifi/README.md), `tests/test_open_wifi.py`, the VM case `a-wifi-network-without-a-password`.

### D-263

**Only root asks systemd's services for containers, virtual machines, images and disks, and every open socket among the base's units is on a list that was read (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-540). VIRTUAL (developer build); **[UNTESTED]** on a PC.
- **Context:** since version 257 systemd opens more and more of its services of root to programs over sockets (Varlink), besides the system bus. In the base of 0.1.10 programs can connect to 48 socket units (some are not started), and 9 of them lead to services for containers, virtual machines, images and disks. Most ask for
  an administrator's password before they do something. But they read the program's question first, and `systemd-machined` and `systemd-nsresourced` let a program at the screen do some things without one. Three flaws of `systemd-machined` in 2026 came in that way ([KI-311](known-issues.md), [record](../evidence/fixes/container-services/README.md)).
  [D-236](#d-236) had closed the first of the nine, `systemd-mountfsd`. On the system bus four of these services answer every program: `systemd-machined`, `-importd`, `-portabled` and `-sysupdated`; the last one looks for updates and installs them for a program at the screen without a password.
  One more open socket stands in no file of the base: `systemd-ssh-generator` writes `sshd-unix-local.socket` at each start, for `ssh .host`, and behind it `sshd` runs as root for any program, also while `sshd.service` is off.
- **Decision:**
  1. The same drop-in, `50-tgos-root-only.conf` with `SocketMode=0600`, for `systemd-machined`, `systemd-nsresourced`, `systemd-importd`, `systemd-sysinstall`, `systemd-storage-block`, `systemd-storage-fs`, `systemd-sysext` and `systemd-sysupdate`, and for `sshd-unix-local.socket`. An empty file of the same name in `/etc` takes it back, for each of them.
  2. TGOS replaces the files of `systemd-machined`, `-importd`, `-portabled` and `-sysupdated` for the system bus. Only root may call them, not the group `wheel` either: the PC's owner belongs to it, and so do the PC owner's programs.
  3. `image/build/sockets-check.py` stops a build in which one of the ten is open again or listens elsewhere, or in which another socket unit of the image is open to programs and does not stand in `open-sockets.txt`, which says for each what answers there. The VM case compares the list with what is open on a running PC.
- **Rejected alternatives and why:**
  1. Switch the services off. Root's tools (`machinectl`, `systemd-nspawn`, libvirt) use some of them, and systemd's presets would bring the units back.
  2. A polkit rule that asks for the password. The service would still read what the program sends, as root, before it asks.
  3. Close all sockets that games do not need. Most of the others are the desktop's own: sessions, names of accounts, the journal, the PC's name.
  4. Switch `systemd-ssh-generator` off, by a word on the kernel's command line or a link to `/dev/null`. Root's `ssh .host` would stop, and a new version of systemd could move the word; the drop-in works like the others and is taken back like them.
  5. Leave `systemd-nsresourced` open, for containers without root. Podman, Distrobox and Flatpak do not use it; `systemd-nspawn` without root does, and since [D-236](#d-236) that did not work any more anyway.
- **Consequences:** `machinectl`, `importctl`, `portablectl`, `updatectl` and `storagectl` need `sudo`, and so do `ssh .host` and `ssh machine/NAME`. `systemd-nspawn`, `systemd-vmspawn` and services with `PrivateUsers=managed` do not run without root. A new base with a new open socket stops the build until somebody has read it. A refused call on the bus still starts the service: the bus wakes it before it looks at its rules, and the service never sees the call (seen in a VM, `systemd-machined`). While `systemd-machined` runs, it opens two more sockets itself, for looking up the accounts and addresses of machines, and those two answer every program.
- **Evidence:** E-540, [record](../evidence/fixes/container-services/README.md), `tests/test_sockets_check.py`, `tests/test_open_services.py`, the VM case `systemds-services-for-containers`.

### D-264

**Performance counters, the kernel's encryption service, multipath TCP, and network tools in user namespaces are closed to programs without root, by small guards in the kernel (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-542). VIRTUAL: 18 of 18 checks on a whole PC with a developer build, in both modes, and 8 of 8 for Android's driver; **[UNTESTED]** on a PC, and no game was run with the guards.
- **Context:** these parts are built into Fedora's kernel. The lists of closed modules ([D-220](#d-220), [D-221](#d-221)) do not reach them, and the kernel has no setting that leaves them to root. Every program reaches them, some of them because it is its own administrator in a user namespace. The kernel project's records of 2026 name them often:
  54 flaws in the performance counters, 50 in multipath TCP, 119 in traffic control, 200 in the firewall's code, 37 in the sockets for packets by hand, about 12 in the encryption service. 7.3.9, the kernel of 0.1.10, still has 24 of all these by the records ([KI-313](known-issues.md), [record](../evidence/fixes/kernel-guards/README.md)). No game that was looked at needs one of them.
- **Decision:**
  1. `tgos-kernel-guards` replaces `tgos-android-driver` ([D-241](#d-241)) and works the same way: BPF LSM programs, written and loaded by a Python program without further libraries, before `systemd-logind`. They refuse a program without root: the opening of a performance counter without the right to them (`CAP_PERFMON`); a socket of the encryption service (`AF_ALG`); a socket of multipath TCP, for everybody, with the
     answer "no such protocol"; and, in a user namespace of its own, sockets for packets by hand (`AF_PACKET`, `AF_XDP`) and changes of traffic control.
  2. In Protected Gaming Mode also the firewall's rules (nftables) in a user namespace. In General Mode they stay open, because containers without root with a network of their own use them.
  3. Each part has its own way back: an empty file, `/etc/tgos/programs-may-use-NAME`, and a restart of the service. So whoever needs one opens one.
  4. When a guard cannot be put in, the others are, the unit stands as failed with the reason, and the PC starts as usual. The same when the kernel was started without BPF by the option `lsm=`: the kernel would take the guards then and never ask them. The build stops at a kernel that lacks what the guards need.
- **Rejected alternatives and why:**
  1. `kernel.perf_event_paranoid=3` or higher. Bazzite's kernel does not know the value (4 changed nothing in the small VM): it is a patch of Debian's and Android's.
  2. `net.mptcp.enabled=0`. It holds for one network, and a program that makes a network of its own has it on again (seen in the small VM).
  3. `crypto.af_alg_restrict=2`, a setting of this kernel for the encryption service. It refuses the service to root too, and so to Bluetooth (seen in the small VM: root got no socket). Its default, 1, leaves a list of methods open to every program.
  4. No user namespaces, or none with a network. Flatpak, Steam's runtime and browsers need them.
  5. Seccomp for the person's session. A filter cannot look at the parts of a message, and one on the session's manager would reach every game, with a cost at each system call.
  6. A kernel of TGOS's own without these parts. The project builds none.
  7. The firewall's rules closed in both modes. Podman's own networks would stop without root, in the mode that promises an open PC.
  8. The questions about traffic control closed too. Programs without root ask such things to show the network, and the changes are where the flaws are.
- **Consequences:** profilers (`perf`, `rr`, Tracy's samples) need `sudo` or the file, and inside a container without root only the file helps; Go programs that listen take plain TCP, and `curl --mptcp` fails; DHCP clients, `tcpdump` and `tc` do not work inside containers that have a user namespace of their own, also those that root starts that way (`systemd-nspawn -U`, Incus), and in Protected Gaming Mode podman's own networks (`podman network create`, and so most projects of podman-compose) and Docker without root do not either (podman's seen in a VM). Containers with podman's usual network, Flatpak, Steam and Bluetooth go on. The guards are not measured, and no check of a verifier looks at them. Root can
  take them out.
- **Evidence:** E-542, [record](../evidence/fixes/kernel-guards/README.md), `tests/test_kernel_guards.py`, `lab/small-kernel-vm.py`, the VM cases `kernel-parts-that-no-game-needs` and `androids-driver-and-programs`.

### D-340

**A judge sees which published repairs the started kernel lacks: K-15, shown and not counted (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-662). UNIT, with genuine measurements of 0.1.8 and of a developer build; **[UNTESTED]** on a PC.
- **Context:** whoever takes over the kernel after an honest start can undo every protection, and no measurement of the start shows it. The way there is mostly a published flaw. 0.1.10's kernel has 552 by the kernel project's records. By reading, a program without root can reach 85 of them with the guards of [D-264](#d-264), of which [D-341](#d-341) closes four, and up to 107 on 0.1.10, which has none of these
  (E-660, [record](../evidence/fixes/kernel-flaws-7.3.9/README.md)). The verdict said nothing about it: K-10 names the TGOS version that a kernel belongs to, and a kernel with a thousand published flaws passes it. SB-5 does this for GRUB ([D-183](#d-183)); the kernel had nothing like it.
- **Decision:**
  1. `data/reference/kernel-fixes.json` names, for each kernel of a TGOS version, the later versions of Linux that repaired published flaws which it has: the version, its day, and how many flaws. `tools/kernel-fixes.py` writes the whole file from the kernel project's CVE records and kernel.org's dates. Nobody edits it.
  2. **K-15** looks up the kernel that the firmware measured into PCR 4: a warning with the first missing repair and its day, a pass when none is missing, `unknown` for a kernel of no TGOS version, without a list, or when MB-2 does not accept the way of the start, because then another kernel may run. It holds for both ways to start TGOS.
  3. A list knows only what was published when it was read. When it is older than eight days, K-15 does not pass: a newer Linux with repairs came out every four to eight days since 7.3.3, so "nothing is missing" is not to be believed any more. A repair that an old list names as missing is still missing, so then K-15 warns all the same.
  4. K-15 does not count for the verdict.
  5. `tgos verify-result --require-fixes DAYS` lets a relying party set its own limit: the kernel (K-15) and GRUB (SB-5) must have every repair that has been out for longer than that, and the verifier's list of kernel repairs must not be older either. DAYS takes the place of the eight days here. How old its list for GRUB is, a result does not say: SB-5 names no day. Whoever keeps a verifier has to update both lists.
- **Why it does not count:** it would fail every TGOS PC today, on the day of its newest version too, because Bazzite's kernel is a few days behind kernel.org at best. Epic's published list does not ask for it. And a number of flaws is not a danger by itself: many lie in parts that are not built, are closed, or need a device.
- **Rejected alternatives and why:**
  1. *Count it after a grace time (30 days).* A fair rule, and the switch for it is there for whoever wants it. As a part of TGOS's own verdict it would turn PCs `not_met` without any change on them, by a date that Bazzite sets. The question comes back when a version has stood on current kernels for some months.
  2. *Withdraw old kernels from K-10.* That stays for a kernel with a flaw that is known to be used against TGOS's protections ([D-106](#d-106)); it is a decision about one kernel, made by a person.
  3. *Count only flaws that a program can reach.* That needs a person or an AI tool to read some hundred records for each kernel (E-660), and the answer is a matter of judgement. The number by the version is a fact that anybody can check.
  4. *Ask the running kernel for its version.* The PC's own word; the measurement is bound to the TPM.
  5. *Let the verifier fetch the records itself.* 700 MB, from a server that then decides over verdicts. The list is part of what TGOS publishes and signs.
- **Consequences:** every TGOS PC shows one more warning, in everyday words in the simple view ("not counted"). Somebody must run `tools/kernel-fixes.py` when a base changes or a verifier is updated; `tools/new-base.py --records` does it, and an old list makes K-15 `unknown`, not good. Older verifiers have no K-15; `--require-fixes` refuses their results.
- **Evidence:** E-662, [record](../evidence/fixes/kernel-in-time/README.md), `tests/test_kernel_fixes.py`.

### D-341

**Network parts that programs reach in networks of their own are closed there by the guards (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-661). VIRTUAL: on a whole PC in a VM, and answer by answer with the real kernel in small VMs; no real PC and no game yet.
- **Context:** a program without root can make a user namespace and a network of its own, and is its administrator there. Then it can ask the kernel for parts that only makers of routers and data centres use. [D-264](#d-264) closed packets by hand, traffic control and, in Protected Gaming Mode, the firewall's rules. The records of 2026 name more parts that are reached in the same way:
  79 flaws in IPsec's settings (`xfrm`, `af_key`), 37 in tunnels, 26 in the tunnels that hang on routes (segment routing, IOAM, RPL), 11 in the queue that gives packets to a program (`nfnetlink_queue`), 7 in shared next hops. By reading, 7.3.9 still has four that such a program reaches: three in these parts and one in virtual routers (`vrf`) ([KI-380](known-issues.md)).
- **Decision:** `tgos-kernel-guards` refuses more, all of it under its part `network-tools`:
  1. In a network that belongs to a user namespace: the settings of IPsec (`NETLINK_XFRM`, and the four options that give a single socket rules for it) and the firewall's queue (NFQUEUE), in both modes.
  2. There too: a route that puts packets into others, made or taken away, also as one of several ways, and every change of shared next hops. Other routes go on, those with several ways too: a PC with two routers has one, and podman copies it into a container. The guard reads every message, every part of a route and every one of its ways, however many there are; formerly it refused more than 128 messages in one piece.
  3. In every program without root: a kind of socket or of network device that the kernel does not have yet is not loaded for it, except those that programs and containers use: Bluetooth, what the firewall is spoken to with, the administration of Wi-Fi and WireGuard, and the devices `veth`, `bridge`, `vlan`, `macvlan`, `macvtap`, `ipvlan`, `ipvtap`, `vxlan`, `wireguard`, `dummy` and `netkit`.
     Old tunnels, PPP, `vrf`, `team`, `ifb`, InfiniBand and others come for root alone, and so does the kernel's part for NFQUEUE.

  Root on the PC keeps all of it, for VPNs and the PC's own networks.
- **Rejected alternatives and why:**
  1. *Closing the modules for the whole PC* (`blacklist`, as [D-221](#d-221) does) for `sit`, `ip6_tunnel`, `vrf` and `nfnetlink_queue`. VPNs, IPv6 tunnels of providers and programs like OpenSnitch need them, as root. The guard tells the two apart.
  2. *AMD's computing service (`/dev/kfd`) for a group only.* It holds nine of the 85 flaws, more than the network parts that this decision closes (four). [D-272](#d-272) said no, because Blender, video editors and local AI would fall back to the processor without a word. That still holds, and the newer kernel repairs all nine.
  3. *The sound sequencer (`/dev/snd/seq`).* MIDI keyboards, music programs and the music of old Windows games use it.
  4. *Core scheduling (`prctl`)* and *the file system's rare commands* (three and two flaws). By the records core scheduling costs speed at most; of the two in `ext4`, one can lose the data of the program's own file and one can damage the file system. Each would need a guard at a place that every program passes.
  5. *Message queues of the old kind (`kernel.msgmni=0`).* It is not known which programs would stop.
- **Consequences:** inside a container with a user namespace of its own, IPsec, routes with a tunnel, shared next hops, tunnels like `sit` and `gre`, and programs that read the firewall's queue do not work until `/etc/tgos/programs-may-use-network-tools` is there. Networks that podman makes work as D-264 says. Once root has loaded one of the modules, programs in networks of their own can use it, because the
  kernel does not ask for it again (`qrtr` for example, which something in the image loads at the start of a VM).
  For the modules that TGOS closes with files (D-221, D-260) there are two doors now. The owner's file in `/etc/modprobe.d` opens the first, and a program without root still gets no kind of socket or of network device that the kernel does not have yet. The start has to load it: the module's name in `/etc/modules-load.d`. The help page and the files' own texts
  say so since E-739. The guard could also have let these names through when the owner's file is there. The second file does the same without a change to the guard, and opens the one module only, while `programs-may-use-network-tools` opens all of the above. This is the smaller half of the answer to a kernel with published flaws: 4 of the 85 that were left. The larger half is [D-342](#d-342).
- **Evidence:** E-661, [record](../evidence/fixes/kernel-guards/README.md), `tests/test_kernel_guards.py`, `lab/small-kernel-vm.py`, the VM case `kernel-parts-that-no-game-needs`.

### D-342

**A newer Bazzite is noticed the same day, put under TGOS in one step, and can be released alone with a short test plan (2026-12-23)**

- **Status:** accepted (E-663). UNIT; the step made the lists of the last base change again, byte for byte. The daily look counts from the day its file is on `main`. The short way to a release has not been used yet **[UNTESTED]**.
- **Context:** TGOS starts Bazzite's signed kernel unchanged (INV-17), so repairs of the kernel come with a new base and in no other way. From kernel.org to Bazzite's `stable` it took 3 to 10 days for the last versions, and one version was left out. TGOS's own part took 12 days the last time ([record](../evidence/fixes/kernel-in-time/README.md)):
  a newer base was found when somebody looked, the change was a row of steps by hand, and it waited for everything else that a version brings.
- **Decision:**
  1. **A program looks once a day** (`.github/workflows/base-news.yml`) and keeps one issue open while Bazzite has a newer image than `dev` is built on.
  2. **`tools/new-base.py VERSION`** changes everything about a base that needs no person and no VM, and prints the rest.
  3. **A version that only brings a newer kernel** is the last published version with a new base and nothing else, with a test plan of its own ([steps](build-and-test.md#a-version-that-only-brings-a-newer-kernel)). It is the way when the current kernel has a published flaw that a program without root can use to become root or to change protections, or when the next version is more than two weeks away.
  4. The comparison of the bases, the sweep of the new kernel's parameters and the release run stay. They found real faults in the last two base changes ([E-060](../DEVELOPMENT.md); [KI-276](known-issues.md), [KI-277](known-issues.md), [D-230](#d-230)).
- **Rejected alternatives and why:**
  1. *A kernel of TGOS's own, or Fedora's newer one on Bazzite's image.* TGOS would then sign a kernel itself, which no game's maker trusts (K-1 asks for a well-known signer), or lose what Bazzite's kernel has for handhelds, controllers and graphics. Its modules (NVIDIA, controllers) are built and signed for exactly this kernel.
  2. *Always Bazzite's `testing`.* It is up to six days ahead, sometimes not at all, and sometimes behind (on 2026-12-23 it is older than `stable`), and it is what Bazzite itself does not want on every PC yet. `tools/new-base.py --tag testing` takes it for a flaw that cannot wait.
  3. *New bases published without the lab.* A fault in a new kernel, such as KI-276's freeze, would reach every PC within a day.
  4. *Live patches for the running kernel.* Nobody makes them for this kernel, and a module that changes the kernel's code is what lockdown and K-2 are there to refuse.
  5. *A program that changes the base and publishes by itself.* The change logs and new programs with root's rights need a reader ([D-231](#d-231)).
- **Consequences:** one more scheduled run on GitHub, which reads the registry for some seconds a day and may write issues, nothing else. A gap at Bazzite stays: on 2026-12-23 no Bazzite has Linux 7.3.10 or 7.3.11.
- **Evidence:** E-663, [record](../evidence/fixes/kernel-in-time/README.md), `tests/test_new_base.py`, `tests/test_base_news.py`.

### D-266

**systemd's home areas and the helper for Kerberos networks start only on a PC that uses them (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-544). VIRTUAL: 9 of 9 checks on a whole PC with a developer build; **[UNTESTED]** on a PC and in a real Kerberos network.
- **Context:** the VM case for [D-263](#d-263)'s sockets was extended to list every local socket of root that a program without root can connect to on a running PC. There were 32, and each was read. Most are the desktop's own. Four belong to two services that run as root from the start on every PC and that a gaming PC does not need: `systemd-homed`, which keeps accounts in home areas that move from PC to PC (`homectl`), and
  `gssproxy`, which holds the keys of company networks with Kerberos ([KI-312](known-issues.md), [record](../evidence/fixes/services-when-used/README.md)).
- **Decision:** a drop-in for each, `50-tgos-when-used.conf`, with conditions of which one must hold. `systemd-homed` and its two helpers start when its folder of accounts and keys holds something (`/var/lib/systemd/home` or `/etc/systemd/home`) or the file `/etc/tgos/home-areas` is there; `gssproxy` starts when `/etc/krb5.keytab` is there or `/var/lib/gssproxy/clients` holds something. The VM case fails when an open socket of root is not among those that were read.
- **Rejected alternatives and why:**
  1. Mask both. A PC with a home area would lose its accounts at the update, and one with Kerberos its network drives. The conditions leave such PCs as they are.
  2. Close their sockets with a mode, as in [D-263](#d-263). `systemd-homed`'s sockets are its own and not a unit's, and the services would go on running.
  3. Remove the packages. `systemd-homed` is in a package of the base with others, and `gssproxy` belongs to the NFS client.
  4. Look for home areas in `/home` itself. The first form did. systemd looks at such a place itself, and waits there when it is a network drive that does not answer; everything that asks systemd then waits too (seen with a stand-in for such a drive).
- **Consequences:** the first home area needs one more command before it ([the page for players](when-something-goes-wrong.md)), and so does an area that comes from another PC without its key. `gssproxy` with settings of one's own and a key in another place than `/etc/krb5.keytab` stays off until an empty drop-in of the same name in `/etc` switches it on. When something asks for `systemd-homed` on the bus (the session of an account's services and `run0` do, over
  `pam_systemd_home`), systemd passes the start over and the answer is no; the VM case measures how long that takes and fails over 3 s.
- **Evidence:** E-544, [record](../evidence/fixes/services-when-used/README.md), `tests/test_when_used.py`, the VM case `sockets-of-root-that-any-program-reaches`.

### D-267

**`systemd-resolved` does not ask every computer of a network for a name (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-545). VIRTUAL: 7 of 7 checks with a developer build; the published 0.1.9 fails 2 of them; **[UNTESTED]** on a PC.
- **Context:** `systemd-resolved` asks all computers of a network for a name without a dot (LLMNR), believes the first answer, and waits on port 5355 for others ([KI-315](known-issues.md), [record](../evidence/fixes/open-ports/README.md#e-545-names-that-every-computer-may-answer)). [D-242](#d-242) had
  left it on, so that a PC finds a Windows PC by its bare name. [Microsoft](https://techcommunity.microsoft.com/blog/networkingblog/aligning-on-mdns-ramping-down-netbios-name-resolution-and-llmnr/3290816) announced in 2022 that it wants to switch LLMNR off by default in favour of mDNS, the way behind names that end in `.local`. A [proposal](https://fedoraproject.org/wiki/Changes/Disable_LLMNR_name_resolution) to switch it off in Fedora was announced and not decided; its page was last changed in 2024.
- **Decision:** `/usr/lib/systemd/resolved.conf.d/90-tgos-no-llmnr.conf` sets `LLMNR=no`. The setting holds for every network: systemd takes the stricter one of this value and the one of a connection.
- **Rejected alternatives and why:**
  1. Leave it as it is, because `LLMNR=resolve` answers no questions. The danger is in the answers that the PC believes, not in the ones that it gives.
  2. Off only on public networks. NetworkManager can say it for each connection, but a hostile device at home, a hacked camera for example, can answer as well, and the gain of LLMNR at home is small.
  3. Close Samba's own way too. A program that opens a network drive by a bare name asks all computers by NetBIOS when nothing else knows the name (`name resolve order` in `smb.conf`, by its default). That happens only when a person opens a drive by such a name, and for older network drives it is the way that
     works. It stays open and is listed in KI-315.
  4. Switch Avahi off too. Printers, streaming between PCs and KDE's lists need it, and its names are at least asked for on purpose, by their ending.
- **Consequences:** where the router does not give the network's domain, a computer is found as `NAME.local` or by its address, and not as `NAME` any more, except by Samba. How to bring it back is in the [player's help](when-something-goes-wrong.md).
- **Evidence:** E-545, [record](../evidence/fixes/open-ports/README.md#e-545-names-that-every-computer-may-answer), `tests/test_bare_names.py`, the VM case `what-another-computer-reaches`.

### D-268

**Twelve programs more lose rights of root that no program of the image needs (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-546). VIRTUAL: 7 of 7 checks with a developer build of the desktop edition; the published 0.1.9 fails 2 of them; **[UNTESTED]** on a PC, and of the NVIDIA edition's program only the manual was read.
- **Context:** a setuid program runs as root whoever starts it, so a flaw in one makes any program root. [D-231](#d-231) put all of them on a list and took the right from the two that the new base had brought. The others had stayed because they had always been there. Every program could start 19 of them,
  and 21 on the NVIDIA edition. One hands out more than it should without any flaw: `grub2-set-bootflag boot_success` tells GRUB that this start went well, and GRUB does not count the next one. [D-113](#d-113) keeps Fedora's service from saying so before greenboot's check, but any program could say
  it directly. One that did so at each start, on a PC where `/boot` is writable and the start gets as far as a login, kept the version before from coming back when an update does not work ([KI-117](known-issues.md)).
- **Decision:** `image/build/root-programs.py` takes the setuid bit or the file capabilities from these, and the check of the finished image refuses them afterwards:

  | Program | What it is for | Why it needs no right here |
  |---|---|---|
  | `grub2-set-bootflag` | tells GRUB that a start went well | only greenboot's check may say that, and it runs as root |
  | `chage`, `chfn`, `gpasswd` | the age of the own password, the own full name, a group with an administrator of its own | behind `sudo` they work as before. `chfn` refused everybody but root already (`login.defs` has no `CHFN_RESTRICT`), and System Settings uses AccountsService |
  | `pam_timestamp_check` | passwords that Fedora's old configuration programs remember | the base has none of those programs |
  | `vmware-user-suid-wrapper` | copy and paste in a VMware guest | TGOS is made for real PCs |
  | `lxc-user-nic` | network cards for LXC containers without root | the base allows nobody one; Waydroid starts its container as root |
  | `Xorg.wrap` (NVIDIA edition) | an X server as root, where the graphics driver cannot set the mode in the kernel ([manual](https://man.archlinux.org/man/Xorg.wrap.1)) | the desktop and the game mode use Wayland |
  | `dbus-daemon-launch-helper` | starts services for `dbus-daemon` | the system bus is `dbus-broker` |
  | `arping`, `clockdiff`, GStreamer's `gst-ptp-helper` (capabilities) | network tools, and the clock of sound studios | `sudo`, or nobody |

- **What keeps the right, and why:** `sudo`, `su`, `pkexec` and polkit's helper; `passwd` and `unix_chkpwd` (the lock screen); `mount`, `umount` and `mount.nfs`, because the file manager opens a network drive that `/etc/fstab` allows to everybody; `fusermount` and `fusermount3` (AppImages, Flatpak's files);
  `newgrp`, which many guides name after `usermod -aG`; and NVIDIA's `nvidia-modprobe`. These are 13, one of them on the NVIDIA edition only.
- **Rejected alternatives and why:**
  1. Take the packages out. Others need them, and a base that brings one back would bring the right back too.
  2. Take the right from `mount` and `mount.nfs` as well. People who keep games or films on a network drive would get an error at a click.
  3. Replace `sudo` by `run0`, which has no setuid bit. Every guide for Bazzite says `sudo`; that is a decision of its own.
- **Consequences:** `chage -l`, `chfn`, `gpasswd` and `arping` need `sudo` in front. In a VMware guest copy and paste with the host may stop. A script that calls one of them as an ordinary account gets an error, except from `grub2-set-bootflag`, which says that it does nothing and ends without one.
- **Evidence:** E-546, [record](../evidence/fixes/root-programs/README.md), `tests/test_root_programs.py`, the VM case `programs-that-run-as-root-for-anybody`.

### D-269

**The TPM opens an encrypted disk with a PIN, and no initramfs is built on the PC for it (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-547). VIRTUAL: 13 of 13 checks with a developer build; the published 0.1.9 fails the one about the PIN; **[UNTESTED]** on a PC.
- **Context:** Bazzite's `ujust setup-luks-tpm-unlock` lets the TPM hold a key for the encrypted disk. Its usual answers make a key without a PIN, bound to the PCRs 7 and 14, and every system that starts through the same certificates gets it from the TPM ([KI-316](known-issues.md)). The recipe also has lines that let the PC build an
  initramfs of its own. They would end the verdict of Protected Gaming Mode and the updates by `bootc`. They do not run here, because a second fault in the script hides the first ([record](../evidence/fixes/disk-unlock/README.md)). Our records had said that they run ([KI-135](known-issues.md)).
- **Decision:**
  1. TGOS brings programs of its own at the recipes' places, `/usr/libexec/luks-enable-tpm2-autounlock` and `luks-disable-tpm2-autounlock`. The recipes and their names stay.
  2. The first makes a key with a PIN. A key without one needs `WITHOUT PIN` typed out, after the text has said what that gives up.
  3. It builds no initramfs, and offers to go back to the image's where the PC has one that was built for the TPM. The build of the image stops when its initramfs lacks what the TPM's key needs.
  4. The key stays bound to the PCRs 7 and 14, as in Bazzite's program; systemd's own default is PCR 7.
  5. Bazzite's warning about AMD's older processors stays in another form: it is shown on those only, and it says what it means for the PIN.
- **Rejected alternatives and why:**
  1. Take the recipe out. The start then asks for the passphrase each time, which is safe. But a short PIN that the TPM protects against guessing is easier to live with than a long passphrase, and people who type less are more likely to encrypt at all.
  2. No way without a PIN. Some PCs must start by themselves, and `systemd-cryptenroll` would do it anyway, without the explanation.
  3. Bind the key to more: the kernel and its command line (PCRs 4, 8, 9), or the deployment that [D-115](#d-115) measures into PCR 11. Each update would end it, and the passphrase would be asked for after each one. systemd's way around this, a policy that the maker of the image signs or one that is computed before each
     update, needs a unified kernel image or a GRUB that measures in a way systemd can compute beforehand; TGOS has neither ([D-019](#d-019)).
  4. Report the recipe's two faults and wait. The report is worth making, and the recipe would still ask for no PIN.
- **Consequences:** the PIN is asked for at each start in place of the passphrase. Wrong PINs count in the TPM, also for Windows on the same PC. After a change of Secure Boot's keys or lists, which Windows updates bring too, the start asks for the passphrase after the PIN, and the recipe has to run again. A key that was made
  without a PIN stays until then. Whoever forgot the PIN gets to the passphrase with a word on the kernel's line, and that one start fails the check K-6 ([help](when-something-goes-wrong.md)). `systemd-cryptenroll` keeps the TPM's storage key at the usual place (`0x81000001`) if none is there, as Windows does. The lab's rule
  stays that such a program is never run on the development PC.
- **Evidence:** E-547, [record](../evidence/fixes/disk-unlock/README.md), `tests/test_disk_unlock.py`, the VM case `an-encrypted-disk-and-the-security-chip`.

### D-270

**The PC does not obey ICMP redirects, and the numbers in programs' filters are hidden (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-548). VIRTUAL: 11 of 11 checks with a developer build; the published 0.1.9 fails 4 of them; **[UNTESTED]** on a PC.
- **Context:** two settings of the kernel were open in the base and cost little. Linux obeys "ICMP redirects", with which a router tells a PC to use another router. Nothing in such a message proves who sent it, and in a study of 2023 another computer's traffic could be led away with a forged one in 109 of
  122 real Wi-Fi networks ([KI-317](known-issues.md)). And the filters that programs give the kernel for their own system calls stand in the kernel's executable memory with the numbers that the program chose, which published attacks on other flaws have used ([record](../evidence/fixes/kernel-settings/README.md)).
- **Decision:**
  1. `accept_redirects = 0` for IPv4 and IPv6 and every network card, in `60-tgos-redirects.conf`, in every mode.
  2. `net.core.bpf_jit_harden = 1` in `60-tgos-packet-filters.conf`. The filters of programs without root are hidden, those of root are not.
  3. The build stops when a file of the base sets another value for a card that TGOS's pattern covers, by its name or by a pattern of its own.
- **Rejected alternatives and why:**
  1. Only redirects to routers that the PC knows (`secure_redirects`). It is on in the kernel and has no effect there, because `shared_media` is on too. With `shared_media=0` it refuses the forged message and the useful one alike, and there is no such setting for IPv6.
  2. Off only in networks without a password. The study got around the encryption of the others too.
  3. `bpf_jit_harden = 2`. It hides the numbers in root's programs too, which include the scheduler extensions for games and TGOS's own guards, and it gains nothing: root loads what it wants.
  4. Wait for the kernel's own default. A proposal of July 2026 would switch the value 1 on for some kernels only.
- **Consequences:** a network with two routers may need a route in its settings ([help](when-something-goes-wrong.md)). A filter costs a program without root a little more for each call that the filter looks at (7 ns for 300 comparisons, less than the noise for rules like Flatpak's), and up to 1.3 ms more once, when it is loaded. The names
  of BPF programs are gone from `/proc/kallsyms`. Whoever switches `net.ipv4.ip_forward` on and off again has the kernel obey over IPv4 until the next restart or `systemctl restart systemd-sysctl`; the kernel does that by itself. A verifier sees neither setting.
- **Evidence:** E-548, [record](../evidence/fixes/kernel-settings/README.md), `tests/test_sysctl_check.py`, the VM case `settings-of-the-kernel-that-the-base-leaves-open`.

### D-271

**An SD card is mounted when the PC is unlocked, not before (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-550). VIRTUAL: 17 of 17 checks with a developer build; the published 0.1.9 fails 4 of them; **[UNTESTED]** on a PC.
- **Context:** Bazzite has root repair and mount every SD card, and every disk with the name `steamgames`, as soon as it is plugged in, so that games on it are ready. It does so also at the login screen and while the screen is locked
  ([KI-318](known-issues.md)). The kernel's file systems are not made for disks that somebody prepared to do harm, and a stranger at a locked PC should not reach them. With an encrypted disk ([D-269](#d-269)) the lock screen is all that protects a PC that
  runs.
- **Decision:**
  1. A line in the base's `block-device-event.sh` waits, before the repair and the mount, until the session at the PC's own screen is a person's and is not locked. Then everything goes on as before.
  2. What `logind` does not answer counts as locked.
  3. `logind` forgets that the screen is locked when it is started again, so Plasma's lock screen itself counts too.
  4. The build stops when one of the base's five files for this has changed at all, when another file starts one of its scripts, or when another udev rule names a mount.
- **Rejected alternatives and why:**
  1. No mounting without a click. People who keep games on a card would lose what works today, also with the screen open.
  2. Leave out what was plugged in while the PC was locked. The card would stay closed after the unlocking, and nobody would know why.
  3. A udev rule that starts nothing while the screen is locked. A rule runs once, at the moment of plugging in, and cannot wait.
  4. No new USB devices at all while the screen is locked, as GNOME does with USBGuard. It would not have been enough here, because an SD card in the PC's own reader need not be a USB device. *Later (the same day):* new USB devices wait too, except keyboards, mice and hubs
     ([D-273](#d-273)).
- **Consequences:** a PC at whose login screen nobody logs in does not open its cards any more. A card that is in at the start is ready after the login, not before. A small program asks `logind` every two seconds while a card waits. Each new base with other files for this stops the build until somebody has read them.
- **Evidence:** E-550, [record](../evidence/fixes/card-when-unlocked/README.md), `tests/test_card_wait.py`, the VM case `a-card-waits-until-the-pc-is-unlocked`.

### D-272

**Only root and the group `render` use the AI processor (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-551). UNIT; **[UNTESTED]** on a PC with such a processor.
- **Context:** new processors from AMD and Intel have a part for AI calculations (NPU). The kernel loads its driver at the start, and systemd gives its device to every program (Fedora: mode 0666), as it does with the graphics card. A game needs the graphics
  card. Nothing on this system needs the AI processor. Its drivers are young: the kernel's records name 40 flaws in AMD's, 37 of them in 2026, among them writes past the end of memory and uses of freed memory that begin with a program's request.
- **Decision:** `72-tgos-ai-processor.rules` gives `/dev/accel/accel*` to root and the group `render`. The build stops when a rule of the base gives it to anybody else.
- **Rejected alternatives and why:**
  1. Not loading the drivers. The part would then stay switched on without anybody to switch it off, which could cost a handheld battery **[UNTESTED]**, and a program that uses it would need more than a group.
  2. The same for `/dev/kfd`, the graphics card's part for calculations, with 104 published flaws, 67 of them in 2026. Programs that people do use on a gaming PC need it (Blender, video editors, local AI on an AMD card), and they would fall back to the processor without a word.
  3. Leaving it, because the records name no flaw of the two drivers that is open in 7.3.9. The next one is a matter of weeks at this year's rate, and an update of the base takes longer.
- **Consequences:** whoever runs an AI program on the NPU joins the group first ([help](when-something-goes-wrong.md)). Intel's guide asks for the same. That person's Flatpaks with access to all devices then reach it, and so does Distrobox; Podman without root needs `--group-add keep-groups` **[UNTESTED]**.
- **Evidence:** E-551, [record](../evidence/fixes/ai-processor/README.md), `tests/test_ai_processor.py`.

### D-273

**A USB device that is plugged in while the PC is locked waits until it is unlocked, except keyboards, mice and hubs (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-552). Shown in a VM with the whole image (42 of 42 checks) and in a small VM with the base's own kernel (28 of 28); **[UNTESTED]** on a PC and with real devices.
- **Context:** the kernel gives a new USB device to one of about 350 drivers, and the device says which. A stranger at a locked PC reaches all of them past the lock screen ([KI-320](known-issues.md)). In 2025 this was described as the way by which a commercial tool opened locked Android phones. In 2026
  alone the kernel's records name 305 flaws in USB drivers that are no HID drivers, and 103 in HID drivers for single models.
- **Decision:**
  1. While nobody is logged in at the PC's own screen or that screen is locked, no driver and no program gets a new USB device. When somebody unlocks the PC the device works, without a question.
  2. HID devices (keyboards, mice, security keys) and hubs work at once. They are bound to the kernel's driver for them by name, and HID devices get the plain driver, not the one for their model, until the PC is unlocked.
  3. A device that was there before, at the same port and with the same description and serial number, goes on. A PC wakes up at the lock screen, and what lost its power in the sleep has to come back.
  4. Nothing waits in the first minute after a start. A sleep counts as a part of that minute (E-724).
  5. When the program dies, it starts again and what waited still waits, however often that happens. Only an open screen lets everything in then (changed by [D-371](#d-371); until E-724 five new starts in two minutes were enough).
  6. Each part of a device is let in once, so what an administrator or a rule of `udev`'s switches off stays off.
  7. It is on for everybody, with one line in the [help](when-something-goes-wrong.md) that switches it off.
- **Rejected alternatives and why:**
  1. USBGuard. It decides for whole devices, has a list of rules that a person has to keep, and does not know Plasma's lock screen. For the same end the kernel's switch for the parts of a device needs no list, and a keyboard with a disk in it stays a keyboard.
  2. Holding back keyboards too. Whoever has only one, and unplugs it, would be locked out.
  3. Letting in Bluetooth adapters as well, for people whose only keyboard is wireless. The adapter that is there goes on. A new one opens a large part of the kernel to whoever built it, and any USB keyboard or a restart helps the person.
  4. A notice when a device waits. The lock screen cannot show one, and after the unlocking the device works.
  5. Switched off by default, as in GNOME. Nobody who needs it would know that it is there. With the screen open nothing changes.
- **Consequences:** a headset, a stick, a printer or an Xbox controller that is plugged in at the lock screen works a moment later, after the unlocking. PCs at whose screen nobody logs in have to switch it off to use a new device. A small service runs on every PC; it sleeps until a device comes or `logind` says something,
  and looks at the screen every 30 seconds.
- **Limits:** when the PC falls asleep in the moment in which it is locked, the sleep can come before the switches are closed. What is plugged in during that sleep can have a driver at the wake-up until the program looks, and loses it then ([D-372](#d-372)). The same holds for [D-274](#d-274) to [D-276](#d-276).
- **Evidence:** E-552, E-724, [record](../evidence/fixes/usb-while-locked/README.md), `tests/test_devices_while_locked.py`, the VM case `a-usb-device-waits-until-the-pc-is-unlocked`.

### D-274

**PCI Express and Thunderbolt devices that are plugged in while the PC is locked wait too, except bridges and USB controllers (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-553). Shown in a VM with the whole image (18 of 18 checks) and in a small VM with the base's own kernel (25 of 25); **[UNTESTED]** on a PC and with Thunderbolt.
- **Context:** [D-273](#d-273) left PCI Express open. A Thunderbolt or USB4 socket carries it, and a new device there reaches 592 drivers ([KI-321](known-issues.md)). `boltd` lets a new device in without a question when the firmware protects the memory with the IOMMU.
- **Decision:**
  1. While nobody is logged in at the PC's own screen or that screen is locked, `drivers_autoprobe` of the buses `pci` and `thunderbolt` is 0. At the unlocking every device that waited gets its driver.
  2. Bridges and USB controllers get the driver of their kind, by name, because the keyboard of a dock may be behind them.
  3. A device that was in the same slot with the same numbers while the PC was unlocked gets its driver at once.
  4. A driver that is loaded while the PC is locked gets the devices that were there before, and no new ones.
  5. The service of D-273 does it, so there is one program, one set of rules and one line that switches it off. It is called `tgos-devices-while-locked.service` now.
- **Rejected alternatives and why:**
  1. To tell `boltd` to ask (`AuthMode`), or to answer for it. It knows only Thunderbolt, not OCuLink. It decides about whole docks, with the keyboard behind them. And a dock that somebody has used before would have to be let in by hand after each sleep.
  2. To hold back only what the kernel calls `removable`. The firmware says which sockets lead outside, and not every firmware does.
  3. To switch PCI Express over Thunderbolt off for good. Docks and external graphics cards need it.
- **Consequences:** a dock's network card, or an external graphics card, that is plugged in for the first time at the lock screen works a moment after the unlocking. A driver that is loaded while the PC is locked gets its devices about a tenth of a second later than before. A slow driver of a device that comes back holds up the program, and with it a keyboard at the same dock, for the seconds that it takes.
- **Evidence:** E-553, [record](../evidence/fixes/pci-while-locked/README.md), `tests/test_devices_while_locked.py`, the VM case `a-pci-device-waits-until-the-pc-is-unlocked`.

### D-275

**SD cards, devices in the card slot, memory sticks and FireWire devices that are plugged in while the PC is locked wait too (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-554). Shown in a VM with the whole image (17 of 17 checks) and in a small VM with the base's own kernel (11 of 11), with SD cards; **[UNTESTED]** on a PC, with a device in the card slot (SDIO), with a memory stick and with FireWire.
- **Context:** [D-273](#d-273) and [D-274](#d-274) left two sockets that a person reaches from outside. What is in a slot for SD cards may be a disk, whose partition table the kernel reads at once, or a device with one of 22 drivers, most of them for Wi-Fi ([KI-322](known-issues.md)). At FireWire a device
  reaches 12 drivers, and the one for disks opens the controller's direct way to the lowest 4 GB of the PC's memory for that device. [D-271](#d-271) keeps a card from being mounted, not from the kernel.
- **Decision:**
  1. The rule of D-274 also holds for the kernel's buses `mmc`, `sdio`, `memstick` and `firewire`. They have the same switch.
  2. An SD card is known by its own number (CID), its size and its slot. Its name does not count, because a card may choose a part of it anew each time. A FireWire device is known by its number (GUID).
- **Rejected alternatives and why:**
  1. To leave the 22 drivers for devices in the card slot out of the image. Some small laptops and tablets have their Wi-Fi at this bus.
  2. To leave FireWire out of the image. Some people have an audio interface or a camera with it.
  3. PC Card slots (`pcmcia`). A PC that starts TGOS with Secure Boot has none that we know of. ExpressCard is PCI Express or USB, so it is covered.
- **Consequences:** a new SD card that is put in while the PC is locked is there a moment after the unlocking.
- **Limits:** a disk at an eSATA socket, or in a bay for bare SATA disks, is not held back. The kernel reads its partition table as before, and nothing mounts it ([D-271](#d-271)). Its bus (`scsi`) has the same switch, but USB disks and the PC's own hang there too, so it needs a way of its own to know what was there before. It is in the [roadmap](roadmap.md).
- **Evidence:** E-554, [record](../evidence/fixes/cards-while-locked/README.md), `tests/test_devices_while_locked.py`, the VM case `a-new-sd-card-waits-until-the-pc-is-unlocked`.

### D-276

**While the PC is locked the kernel asks no empty card reader or DVD drive for a new card or disc (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-555). Shown in a VM with the whole image (25 of 25 checks) and in a small VM with the base's own kernel (12 of 12); **[UNTESTED]** on a PC, and with a disc that is put into or taken out of a DVD drive.
- **Context:** many card readers, also built-in ones, are USB disks to the kernel. The reader itself was there before the PC was locked, so [D-273](#d-273) lets it go on, and [D-275](#d-275) only knows cards in a slot of their own. The kernel asks such a reader every two seconds whether its card has changed. When it has, `udev` opens the
  disk, and the kernel reads the new card's partition table ([KI-323](known-issues.md)). Of a disc in a DVD drive the kernel reads no partition table, but `udev` looks at what is on it, as root.
- **Decision:** `tgos-devices-while-locked.service` does three things when the PC is locked.
  1. A reader or drive that is not empty gets an interval of its own (`events_poll_msecs`): twice a second for a card reader, every two seconds for a DVD drive. So the kernel still notices when somebody takes the card out, and `udisks` takes its folder away. For a disc `systemd` does that (`60-cdrom_id.rules`).
  2. For all others the kernel's `block.events_dfl_poll_msecs` becomes 0. An empty reader is not asked.
  3. When a reader is empty, its own interval ends, too. The next card waits. A reader counts as empty when the kernel says so (its size is 0), and a DVD drive when `udev` has looked and found no disc.

  At the unlocking everything is as before, and the kernel asks at once. If somebody sets another value than 0 while the PC is locked, as `udev` does at the start of the PC, that one is kept for the unlocking.
- **Rejected alternatives and why:**
  1. To ask no reader at all. That was the first version. An independent review showed what it breaks: when a card in use is swapped, the kernel sees at the unlocking only that there is a card, as before. The folder of the first card stays, and what a program writes there lands on the other card and damages it.
  2. To stop asking when the kernel counts a change (`diskseq`). That was the second version. A reader may say "changed" with the same card in it, for example after a sleep. Then nobody asked it any more, and the damage was the same as with the first version.
  3. To take the disk's driver away, as for a USB device that waits. The card that is in the reader would be lost to programs that use it.
  4. To ask only for cards whose folder is open. A card can be in use in other ways (encryption, a virtual machine), and one that is missed is damaged.
  5. A rule for `udev` that leaves a new card alone while the PC is locked. It would have to stand before the base's own rules and follow each change in them.
- **Consequences:** a card that is taken out and put back while the PC is locked is there again only after the unlocking. Who swaps the card in a reader within one or two seconds still gets the new one read, and in a DVD drive within about three. A known reader that is unplugged and comes back works again ([D-273](#d-273)), and the card that is in it then is read.
- **Evidence:** E-555, [record](../evidence/fixes/cards-while-locked/README.md#card-readers-at-usb-and-dvd-drives-e-555), `tests/test_devices_while_locked.py`, the VM case `a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked`.

### D-277

**input-remapper's helper of root opens only pipes that belong to the person, and writes no file**

- **Status:** accepted, for the version after 0.1.10 (E-557). Shown in a VM with the whole image (11 of 11 checks) and with the base's own files; **[UNTESTED]** on a PC.
- **Context:** input-remapper's window starts a helper as root, after the administrator's password, because only root may read keyboards and mice ([D-075](#d-075)). The helper trusted folders that belong to the person ([KI-110](known-issues.md)). The makers of that part get the details first; they are added here afterwards.
- **Decision:** the build changes four files of input-remapper (`image/build/remapper-pipes.py`), and TGOS's rule for polkit gets a part more (`49-tgos-ask-first.rules`):
  1. The pipes' folder is `/run/user/<number of the account>/input-remapper`. systemd makes `/run/user/<number>` for each person who logs in, and no other account can write there.
  2. The helper makes no pipe and no folder. It looks at what lies there without opening it (`O_PATH`), goes on only with a pipe that belongs to the person, and opens exactly what it looked at.
  3. What runs as root for a person, by `pkexec` or as the helper, saves neither names of keys nor settings. The service that systemd starts never did.
  4. `pkexec` has root run two commands of `input-remapper-control`: the ones with which the window starts its helper and its service. Each asks for the password every time. `sudo` still runs them all.
  5. The build stops when one of the four files is not the one that was read. An update of the package that changes them is read before it is taken.
- **Rejected:** (1) A line for systemd-tmpfiles that makes the folder as root: the window then cannot put its pipes there. (2) Taking input-remapper out of the image: people use it, and its service for key maps at the start is a different part. (3) Only the new folder: programs of the person still reach it. (4) Waiting for upstream: the change is
  small, and is prepared for them. [D-076](#d-076) had left the Python code alone because an update of the package undoes a change. In an image that cannot happen: the build makes the change again for each version, or stops.
- **Consequences:** another program of the same person can still talk to the helper, through the window's pipes or, when the window is gone, through its own, and read any keyboard that way. Only input-remapper can close that, by asking who talks to it. The helper ends 15 minutes after it has found its pipes, or up to a minute later while it reads; until it finds them it waits. The advice stays: do not leave the
  window open while you type a password. When the window starts its helper again after the 15 minutes, it asks for the password again. Where `/run/user/<number>` is missing the window does not start; systemd makes it at each login.
- **Evidence:** E-557, [record](../evidence/fixes/remapper-pipes/README.md), `tests/test_remapper_pipes.py`, `tests/test_polkit_check.py`, the VM case `input-remappers-window-and-its-helper-of-root`.

### D-278

**Shells run Homebrew's programs only for the account that Homebrew's folder belongs to**

- **Status:** accepted, for 0.1.10 (E-558). Shown in a VM with the whole image (10 of 10 checks) and with the base's own shells; **[UNTESTED]** on a PC.
- **Context:** at the first start the base unpacks Homebrew into `/home/linuxbrew` and gives the folder to the account with the number 1000, the first one. The base then trusted that folder for other accounts too ([KI-324](known-issues.md)). The makers of that part get the details first; they are added here afterwards.
- **Decision:** the three files ask `/usr/libexec/tgos/tgos-own-homebrew` first. It says yes to the account that owns the folder, never to root. The upper folder, `/home/linuxbrew`, has to belong to the same account or to root, because its owner can put something else in the place of the folder at any moment. The build takes the folder out of `secure_path` in
  `/etc/sudoers`. `image/build/homebrew-owner.py` makes the changes, and stops the build when one of the three files is not the one that was read, or when a file for logins, services, the menu or `ujust` names the folder in a new way.
- **Rejected:** (1) No Homebrew: people use it, and `ujust` installs programs with it. (2) A yes for every account but root: Homebrew itself is made for one account. (3) A yes when nobody but the owner can write there, whoever asks: the owner is the one it is about.
  (4) Asking only for shells that are interactive: a desktop's start is not, and it is the one that everybody passes.
- **Consequences:** a second account does not find programs that the first one installed with Homebrew. Whoever trusts them adds one line to their own `~/.bashrc`: `eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv)"`. `sudo NAME` does not find a program of Homebrew; `sudo "$(command -v NAME)"` does. `ujust setup-sunshine` has root look for the program that Homebrew installed, to give it the right to see the screen. That script (`/usr/libexec/sunshine-postinst`) now names Homebrew's folder itself, so this still works, and that file is the one thing of the first account that root still
  trusts when somebody asks for it. A click in the Bazzite Portal or in the shop, and `ujust`, start `brew` for whoever asks, also for a second account. Whoever changed `/etc/sudoers` or one of the two files in
  `/etc/profile.d` keeps the old text, as with every file in `/etc`. This does not protect an administrator from the programs of their own account: those can change `~/.bashrc`, and wait for the next `sudo`. It protects the other accounts, and root's own shells.
- **Evidence:** E-558, [record](../evidence/fixes/homebrew-owner/README.md), `tests/test_homebrew_owner.py`, the VM case `homebrews-folder-is-run-only-for-its-owner`.

### D-279

**The daily update leaves Homebrew's programs to a service that is never root**

- **Status:** accepted, for 0.1.10 (E-559). Shown in a VM with the whole image and the real Homebrew; **[UNTESTED]** on a PC.
- **Context:** `uupd` updates the system, the programs from Flathub and those of Homebrew, once a day and whenever somebody asks for it. Its part for Homebrew has more rights than it needs ([KI-324](known-issues.md)). Its makers get the details first.
- **Decision:** `/usr/lib/uupd/config.json` switches that part off (`modules.brew.disable`). `tgos-homebrew-update.service` does the same work, `brew update` and `brew upgrade`, after each successful update of the system. It starts as the account with the number 1000 (`User=`), to which the base gives Homebrew's folder, and cannot get more rights (`NoNewPrivileges=`). The build asks
  `uupd config-dump` whether the setting arrived, and stops when it did not.
- **Rejected:** (1) To keep `uupd`'s part and guard it from outside: nothing that was thought of is certain. (2) To repair `uupd` here: it is a compiled program of another project, and gets a report. (3) The base's own `brew-update.timer` and `brew-upgrade.timer`, which also work as account 1000: they run every six and eight hours, also in the middle of a
  game.
- **Consequences:** Homebrew's programs are updated after the system and no longer when the system's update failed; the next successful one brings them. `ujust update` ends before they are done, and does not show their lines: `journalctl -u tgos-homebrew-update` does. The message that a program needs `sudo` for its update is in that journal too, no longer on the screen. Where Homebrew belongs to another
  account than number 1000, nothing updates it, and its owner runs `brew upgrade`. A file `/etc/uupd/config.json` replaces the whole setting: whoever makes one has to put `"brew": {"disable": true}` into it.
- **Evidence:** E-559, [record](../evidence/fixes/homebrew-owner/README.md), `tests/test_homebrew_owner.py`, the VM case `homebrews-folder-is-run-only-for-its-owner`.

### D-301

**Sunshine's virtual display gets a network that leads nowhere (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-602). Shown in a VM with the whole image (8 of 8 checks); **[UNTESTED]** on a PC, and with Sunshine itself.
- **Context:** Sunshine sends the picture of a PC to another device. `ujust setup-sunshine` can add an entry "Virtual Monitor", which gives such a stream a display of its own with the size of the other device's screen. The program with which the base makes that display (`krfb-virtualmonitor`) could be reached from the network ([KI-347](known-issues.md)). Sunshine takes the picture from the desktop and needs nothing of that. The makers of that part get the details first; they are added here afterwards.
- **Decision:** the build changes two scripts of the base (`sunshine-start-vmon` and `sunshine-stop-vmon`).
  1. The program starts in a network of its own that has no way out. The desktop and the display work as before, because they talk to it through files and not through the network.
  2. Where the PC does not allow such a network, the program starts all the same, and says so. A new password at each start then stands in the way of other computers.
  3. The file with the program's number moves from `/tmp` to the person's own folder in `/run`.
  4. The build stops when one of the two scripts is not the one that was read, or when something else starts the program.
- **Rejected:** (1) Only a new password: the port would stay open. (2) A rule for the firewall: it would have to know the port, and a person's own zone would not have it. (3) No virtual display: people use it for devices with another screen size.
  (4) Another program that makes only the display: the base has none.
- **Consequences:** nobody can look at the virtual display with a VNC program any more. Whoever wants that starts `krfb-virtualmonitor` with a password of their own.
- **Evidence:** E-602, [record](../evidence/fixes/virtual-display/README.md), `tests/test_virtual_monitor.py`, the VM case `a-virtual-display-is-not-on-the-network`.

### D-300

**A program of TGOS makes Steam's folders on an SD card, and follows no link there (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-600). Shown in a VM with the whole image and an emulated card (12 of 12 checks); **[UNTESTED]** on a PC.
- **Context:** Bazzite mounts an SD card, and a disk with the name `steamgames`, by itself. Root then makes two folders for Steam on a card with btrfs, without copy-on-write, and gives them to the first account. An administrator can also have Proton's folder shown on cards with FAT, exFAT or NTFS. But what lies on a card was written by somebody else, or by any program of the person ([KI-345](known-issues.md)). The makers of that part get the details first; they are added here afterwards.
- **Decision:** `tgos-card-folders` takes the place of those lines in the base's script.
  1. It opens each folder by its name in the open folder before it, and refuses `steamapps` when it is a link or when something else is mounted there. Owner, flag and mount are set on the open folder, and what it makes or deletes is named only inside an open folder of the card.
  2. The folder in the person's home is made and opened with the person's rights.
  3. When it refuses something, the card stays mounted and can be used. Only the folders are missing then. The journal says why.
  4. The build stops when the base's lines are not the ones that were read, or when the script still names something below the mount.
- **Rejected alternatives and why:**
  1. To do it all with the person's rights. A card from another PC, on which the folders belong to somebody else, would lose what works today.
  2. To leave the folders to Steam. It makes ordinary ones. The base's note says that this goes wrong with Steam's downloads on a compressed file system.
  3. To check first and then go on by name: what was checked can change in between.
  4. To drop the setting for Proton's folder, which is off by default. Somebody who has turned it on needs it for games on such a card.
- **Consequences:** a card on which somebody made `steamapps` itself a link, to another folder on the same card, gets no new folders any more. As before, an ordinary `downloading` or `temp` is deleted with what lies in it and made anew, and a subvolume stays. A new base with other lines stops the build until somebody has read them.
- **Evidence:** E-600, [record](../evidence/fixes/card-folders/README.md), `tests/test_card_folders.py`, the VM case `steams-folders-are-made-on-an-sd-card`.

### D-303

**A keyboard that was plugged in while the PC was locked is named in a message after the unlocking (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-604). Shown in a VM with the whole image and an emulated keyboard (10 of 10 checks); **[UNTESTED]** on a PC and with a real keyboard.
- **Context:** [D-273](#d-273) lets a new keyboard work at the lock screen, since whoever has only one could not unlock the PC otherwise. Small devices are sold that say they are a keyboard and type what somebody has written into them. Behind the lock screen such a device reaches nothing. It can wait for the unlocking, and then it types
  in the person's name ([KI-349](known-issues.md)).
- **Decision:**
  1. At the unlocking `tgos-devices-while-locked` looks for devices at USB that have a key for text (a letter, a digit or a sign), and that were not at the PC while it was unlocked. Their names go into a file in `/run`.
  2. A desktop message for the person at the screen names them, and says to pull out what they did not plug in. It stays until it is closed. Each unlocking is told of once. Quotation marks in a name are shown as simple ones, so that a device cannot end its own and go on in TGOS's words (E-725).
  3. A keyboard that was there before is not named, also not at another port: the ports of a dock can change.
- **Rejected:** (1) The keyboard works only after a click. Whoever puts a laptop into its dock while it is locked would find the keyboard there dead, every time. (2) A message for each new keyboard, also with the screen open: the person has just plugged it in. (3) A list of trusted keyboards that outlives a start: a copy of one of them would then never be named, and
  the list would say which devices a person has had.
- **Consequences:** a laptop that is put into a dock while it is locked shows the message once after each start of the PC. Mice for games often have a keyboard inside for their extra buttons, and are named too.
- **Limits:** the message comes after the unlocking, and a device that types at once is faster. A device can also pretend to be a mouse at first and a keyboard later, or copy the description of the keyboard that is there. A new keyboard at a wireless receiver that was there before, or over Bluetooth, is not named. Neither is one that is there when the PC starts, or that comes in the first minute after that: somebody at a locked PC can restart it with their device in place.
- **Evidence:** E-604, [record](../evidence/fixes/keyboard-while-locked/README.md), `tests/test_keyboard_notice.py`, `tests/test_devices_while_locked.py`, the VM case `a-keyboard-at-a-locked-pc-is-named-after-the-unlocking`.

### D-304

**An older version does not come by itself as an update; a bad version is taken back by a new one with a higher number (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-605). It changes [D-028](#d-028). Shown in a VM with the whole image (17 of 17 checks); **[UNTESTED]** on a PC and with GitHub's registry.
- **Context:** D-028 left the risk of an old signed version open on purpose, because moving `stable` back was the way to take a bad version back. Two things have changed since. [D-088](#d-088) says that a take-back is a new version with its own number and its own release run, since only that reaches PCs with added packages. And the list of repaired flaws has grown: each one
  that a release repairs would come back with an older version.
- **Decision:**
  1. After each update `tgos-failed-updates` compares the number of the version that was loaded with the running one's. At the same address a lower number is removed again, in the way that [D-036](#d-036) removes a version that failed here.
  2. The person is told once, at the first login after the next restart, and `ujust tgos-updates status` and the page Updates name the version and the reason.
  3. What a person does by hand counts: `ujust tgos-updates back`, a version loaded with `sudo bootc upgrade`, and a change of the address.
  4. A bad version is taken back by publishing the older content under a higher number. Moving `stable` back still helps at once: it keeps the bad version from the PCs that do not have it yet. The run says both.
- **What it costs:** a PC that already runs the bad version does not go back the next day by itself. It waits for the new number, which needs a build and a release run, some hours. The daily update looks once a day, so for most PCs that is the same day or one later. Until then nothing tells such a PC that its version was taken back, except the page for releases: the message at the login comes after a restart and names the page Updates, which shows how to go back. A PC that has loaded the bad version and not started it yet starts it at the next restart, as before, and now stays on it.
- **Rejected:** (1) A second signature that says "this older version may replace that newer one". It would keep the quick way, but the job that moves `stable` would need the signing key, which is kept to one job, and each PC would need a reader of its own for such statements. (2) To compare dates, as rpm-ostree does: TGOS's images carry the date of their Bazzite base, and a later version may have
  an older base (D-088). (3) A lowest version that is stored on the PC. It would also hold after a person has gone back, and would then refuse the updates in between; the running version is what a person chose. (4) To stop the update before it loads anything, instead of looking at what it loaded: the address can name something else a moment later. It was added on top the same day ([D-305](#d-305)).
- **Consequences:** the threat model's row is **[PARTIAL]** now, no longer open. What stays is in the [record](../evidence/fixes/older-update/README.md#what-stays). The most important: whoever changes what the address names can still withhold newer versions, and nothing tells the PC.
- **Evidence:** E-605, [record](../evidence/fixes/older-update/README.md), `tests/test_older_update.py`, the VM case `an-older-version-does-not-come-by-itself`.

### D-305

**TGOS asks what the address names before an update, and downloads nothing that it would remove again (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-606). It adds to [D-036](#d-036) and [D-304](#d-304). Shown in a VM with the whole image (17 of 17 checks); **[UNTESTED]** on a PC and with GitHub's registry on a whole system.
- **Context:** `tgos-failed-updates` removed a version that failed here, that a person left, or that is older than the running one after the daily update had loaded it. That cost what a person had loaded for the next start, and probably a download each day when the version was not on the PC any more (0.27 GB for 0.1.9 on a PC with 0.1.8, more with another base). An older version could also start after a shutdown in the middle of the update.
- **Decision:**
  1. `uupd` starts `bootc` and `rpm-ostree` through two small programs, which it is told by the environment. Before an upgrade they ask the registry for the digest and the version that the address names.
  2. If that version would have to be removed again, the upgrade is left out, and the journal says why. The rest of `uupd`'s work goes on.
  3. Without an answer the upgrade goes on. The look afterwards stays, because the address may name something else a moment later.
  4. The image build stops when `uupd` no longer takes its tools from the environment, and when one of the two programs does not hand on to its tool.
- **Rejected:** (1) To switch off `uupd`'s system part for one run, by a configuration file or by its command line: the question would come before `uupd` has looked at the network and the battery, and the command of the unit would have to be repeated in TGOS's drop-in. (2) To replace `/usr/bin/bootc`: a person's own command would be changed too. (3) `bootc upgrade --check` or `rpm-ostree upgrade --check`: two answers in two forms, written for people to read, and `bootc` updates no PC with added packages. (4) To ask only when the list is not empty: an older version would still be loaded once. (5) To check the signature of the answer: it decides only that nothing is installed.
- **Consequences:** each daily update sends one request more, of some kilobytes. When a newer version is loaded and the address then goes back past the running version, the loaded one stays and starts; before, it was replaced and removed by accident. A version is taken back by a higher number ([D-304](#d-304)). With an error in the two programs `uupd` could not update the system at all; they do nothing but ask and hand on, and the build tries both.
- **Evidence:** E-606, [record](../evidence/fixes/ask-before-the-update/README.md), `tests/test_ask_first.py`, the VM case `an-older-version-does-not-come-by-itself`.

### D-306

**wpa_supplicant and avahi-daemon keep only the rights they use (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-607). Shown in a small VM and in a VM with the whole image, where SELinux runs too (31 of 31 checks, VIRTUAL); **[UNTESTED]** with a real Wi-Fi card.
- **Context:** both run at every start and read what strangers send: `wpa_supplicant` the frames of every radio nearby, before any password was checked, and `avahi-daemon` the questions and answers of every computer of the network. The base starts both as root without any
  limit but SELinux's ([KI-352](known-issues.md)). `NetworkManager` and `bluetoothd` have limits from their makers. The NixOS distribution limits these two in the same way ([wpa_supplicant](https://github.com/NixOS/nixpkgs/blob/master/nixos/modules/services/networking/wpa_supplicant.nix),
  [avahi-daemon](https://github.com/NixOS/nixpkgs/blob/master/nixos/modules/services/networking/avahi-daemon.nix)), so there is experience with it.
- **Decision:**
  1. A file beside each unit, `20-tgos-sandbox.conf`, leaves `wpa_supplicant` 4 of root's 41 rights and `avahi-daemon` 6. The files of the system are read-only for both, and so is `/run` but for the folder of each. Neither can load modules or BPF programs, make namespaces, open disks and
     keyboards, or change kernel settings, except that `wpa_supplicant` may change those of network cards. Of the system calls they get those that services usually need.
  2. `NoNewPrivileges=`, which NixOS sets, is left out. Fedora's SELinux policy lets systemd change to the domains `NetworkManager_t` and `avahi_t` only without it. With it the program would start and work, but in `init_t`, systemd's own domain, which may do nearly everything.
  3. The build stops when the base starts one of the two in another way, sets one of these words itself, or when systemd does not take the limits as they stand (`image/build/network-services.py`).
- **Rejected:** (1) An account of its own and an empty folder as root for `wpa_supplicant`, as in NixOS: certificates in home folders would no longer be found. (2) `iwd` in the place of `wpa_supplicant`: it does not do all kinds of company networks, and Bazzite left it again (its `bazzite-iwd-migration`). (3) The same for `NetworkManager`: it
  starts VPN programs and scripts, whose needs nobody here has read.
- **Consequences:** what was tried works as before, with `wpa_cli` too (E-607). A key for a company's network in the PC's TPM is not reached any more, since the TPM is not among the devices; a smart card is asked over the socket of `pcscd` and should work **[UNTESTED]**. A log file of `wpa_supplicant` in `/var/log`, or a global control socket (`-g`) in `/run`, needs a line `ReadWritePaths=`; without it no log is written, and nothing says so.
  The way back, for each of the two: `sudo mkdir -p /etc/systemd/system/wpa_supplicant.service.d && sudo touch /etc/systemd/system/wpa_supplicant.service.d/20-tgos-sandbox.conf`, and a restart of the PC.
- **Limits:** `wpa_supplicant` still is root's program: it may change the network and read every file that SELinux lets it read. That neither of the two asks systemd over the bus to start a program with all rights is up to SELinux alone. The kernel's own Wi-Fi code and `NetworkManager`, which reads the network's answers for the PC's address, are as before.
- **Evidence:** E-607, [record](../evidence/fixes/network-services-sandbox/README.md), `tests/test_network_services.py`, the VM case `the-networks-services-keep-only-what-they-use`.

### D-320
**Only `tgos-verity-migrate` switches fs-verity on; the programs that load an update do not any more (2026-12-23).**
- **Status:** accepted; for 0.9. VIRTUAL (E-620): whole PCs in VMs, where an update was stopped or the PC restarted at the worst moment, before the change and with it; no real PC. It changes steps of [D-115](#d-115) and carries out what [D-214](#d-214) had put off for 0.1.10.
- **Situation:** since 0.1.9 the repository's setting `ex-integrity.fsverity = maybe` had ostree switch fs-verity on, the kernel's checksums of a file, for each file of an update while it loaded it. `bootc` and ostree
  die at once at SIGTERM or Ctrl+C. When that happens while the kernel is at a file, and btrfs has hardly any room left for its own records (its metadata), the kernel makes the whole file system read-only
  ([KI-285](known-issues.md), [KI-284](known-issues.md)). Every PC loads an update for some minutes on many days. How many PCs have so little room was not measured; a disk that was full once is not enough for it.
- **Decision:**
  1. The setting is `no`. A small unit, `tgos-ostree-setting.service`, writes it at every start, before `uupd`, `rpm-ostreed` or `bootc`'s own unit can load an update: it stays on the disk through an update and a way
     back, and 0.1.9 and 0.1.10 write `maybe`. Each of these units starts it again before itself (a link in its `.wants/`), for a start that could not write it, as on a full disk. If it hangs, systemd kills it after 22
     seconds, or 32 when it waits for the disk (worked out from the unit's limits, not measured), and the updater goes on. `tgos-verity-migrate` looks at the setting once more at the beginning of each run.
  2. The program does all of the work itself, after the update is loaded: the repository's files, then the composefs image of each deployment that was there before the walk, then the mark of D-214. It ends only
     between two files (KI-284). `ostree admin post-copy` is not run any more, so ostree's lock is never held for this.
  3. A file that is still open for writing gets another walk five seconds later, five walks at most. A file that the kernel refuses for another reason ends the run with an error; the unit runs again at the next start and
     with the next update.
  4. systemd waits up to five minutes for the program at a shutdown (in 0.1.10: 15, because of `post-copy`).
- **Why:** the programs that die at once at a signal never make the dangerous call, whatever ends them: a restart, Ctrl+C, a closed terminal. The one program that makes it finishes its file first.
- **What it costs:** an update's files have no fs-verity until the walk is through, so a restart soon after the update is loaded gives one start that is not pinned (K-11 shows it; it counts for no verdict). In the VMs
  that took 7 to 9 s with updates of few new files, about as long as before this decision (5 to 9 s). An update with a new base has many more: 23,051 new files took 32 s there, and all 172,000 files of a system 354 s on a
  disk held at 15 MB/s (E-487). A shutdown can wait for the file that the program is at: 0.7 to 1.0 s for a file of 1 GB in a VM.
- **Rejected alternatives:**
  1. A unit that stops the updaters with SIGSTOP at the shutdown, before systemd ends them. In a small VM that did no harm (0 of 28, E-508), but it helps only at a shutdown, not after Ctrl+C or a kill, and it must also end
     and wake what it stopped, or the shutdown waits. An `ExecStop=` in `uupd.service` would not do it: the unit is a oneshot that is still starting, and systemd does not run `ExecStop=` then (v262 `src/core/service.c`, `service_stop`).
  2. Waiting for the updater at a shutdown. An update can load for many minutes.
  3. A line in `uupd.service` that sets ostree right before each update. It missed what a person loads by hand in the first two minutes of a start (`ujust`, `bootc upgrade`), which a review found.
  4. A kernel of our own with the repair. TGOS takes Bazzite's kernel with its signature. The cure belongs there, and a report is [drafted](upstream/btrfs-verity-rollback-killed.md).
- **What is left:**
  - The restart from 0.1.9 or 0.1.10 while it loads this version still runs the older program and setting. After a way back to one of them the old behaviour is back too.
  - Where the setting cannot be written (on a full disk) or its unit was killed, the update goes on with the setting that is there, `maybe` after 0.1.9 or 0.1.10. An update by hand in a terminal starts no unit that tries
    again before it.
  - A SIGKILL of `tgos-verity-migrate` itself can still do the harm. systemd sends it only after five minutes, and the program is the last one to be ended when memory runs out.
  - A person who has ostree delete a damaged file and fetch it again (`ostree fsck --delete`, then `ostree pull`) gets it back without fs-verity into a version that has its mark, and a protected start cannot read it until
    the next update's walk (read in the source; D-214 says it of a full disk only, and it is so on every disk now). TGOS tells nobody to do that.
- **Evidence:** [evidence/fixes/update-stopped](../evidence/fixes/update-stopped/README.md) (E-620, VIRTUAL); `tests/test_verity_migrate.py` and `tests/test_stop_an_update_lab.py` (UNIT). No real PC has run it.

### D-371

**The program that holds new devices back at a locked PC is never given up, and after a failure only an open screen lets them in (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-724). It changes [D-273](#d-273), point 5. Shown in VMs with the whole image (45 of 45 checks for USB; E-608), and point 5's end in a small VM. **[UNTESTED]** on a PC.
- **Context:** D-273 let everything in when the program had failed five times in two minutes, because a person at an open PC has to be able to use it. So whoever could make the program fail opened a locked PC. A device could: one byte that is no UTF-8 in a name was enough ([KI-412](known-issues.md)). That way is closed, and nobody can say that it was the last one.
- **Decision:**
  1. After each end of the program, a crash too, systemd runs `tgos-devices-while-locked release` (`ExecStopPost=`). It lets in what waits when the screen is open, and does nothing when it is not.
  2. systemd starts the program again for as long as it takes (`StartLimitIntervalSec=0`), after a wait that grows to 30 seconds (`RestartSteps=8`, `RestartMaxDelaySec=30`). `tgos-devices-release.service` is gone.
  3. At a stop systemd's signal is for the program alone (`KillMode=mixed`). It went to its helpers too, and in 5 of 40 shutdowns of a locked PC ended the `systemctl` that the program asks whether the PC shuts down. Everything was let in then.
  4. A stop by an administrator lets everything in, also while the PC is locked, as before. So does `systemctl mask --now`.
  5. systemd itself must have no reason to stop the program, because that looks like a stop by an administrator. So the program says that it is up before it looks at any device: systemd stops one that is not up after 90 seconds, and slow devices can hold the first look up for longer. From then on the watchdog kills it when it
     hangs, and that counts as a failure. And when memory runs out and the kernel ends one of the program's helpers, systemd leaves the program alone (`OOMPolicy=continue`; with the default, `stop`, a locked PC was opened in a small VM, E-608).
- **Nobody is locked out for good:** a keyboard or mouse that the program had let in before it failed goes on. While every start fails, a new one is dead at the lock screen, and so is one that lost its power in a sleep and comes back. When the reason is gone, a new start follows within half a minute, and the keyboard works. If the reason stays, a restart of the PC helps: the kernel's switches are open at a start,
  and the program holds nothing back in the first minute.
- **Rejected alternatives and why:**
  1. Everything is let in after more failures, or after a longer time. Whoever makes the program fail can wait.
  2. Only HID devices are let in when it fails. That is the program's own work, piece by piece; a second program for it could fail for the same reason.
  3. `tgos-devices-release.service` waits for the unlocking. It would be a second unit that has to be stopped when the first one starts again, and the first one would still be given up.
- **Price:** while every start fails, what waits comes up to half a minute after an unlocking. When the screen is locked again after that, or was open when the program failed, nothing is held back until a start gets as far as closing the switches, and what was plugged in until then counts as known (UNIT). A program that always fails is started about twice a minute, and `systemctl` shows it as "activating", never as "failed"; the journal has a line for each. When an administrator stops or masks the unit of a locked PC in the pause between two starts, systemd does not run `release`, and what waits goes on waiting, also after the
  unlocking, until the PC restarts (seen for a stop, UNIT). `sudo /usr/libexec/tgos/tgos-devices-while-locked release` with the screen open lets it in.
- **Evidence:** E-724, E-608, [record](../evidence/fixes/locked-pc-moments/README.md), `tests/test_devices_while_locked.py`, the end of the VM case `a-usb-device-waits-until-the-pc-is-unlocked`.

### D-372

**The PC's way to sleep does not wait until new devices are held back (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10. A limit of [D-273](#d-273) to [D-276](#d-276). THEORETICAL: read in the program, not seen on a PC or in a VM.
- **Context:** when somebody closes the lid of an open PC, Plasma locks the screen and the PC falls asleep. The program hears of the locking at the same time, asks `loginctl` and `pgrep`, and then closes the kernel's switches. On a slow PC the sleep can come first. What is plugged in during that sleep then gets its driver at the wake-up, and the kernel reads the
  partition table of a disk, before the program looks and takes the driver away.
- **Decision:** the limit stays, and is named here and in the [release criteria](release-criteria-0.9.md), 12.4.
- **Rejected alternatives and why:**
  1. A delay lock of `logind` (`Inhibit`, "sleep", "delay"), which the program gives back when the switches are closed. A lock lives as long as a file that `logind` hands over on the bus, which the program cannot take with the base's command line tools. It needs a D-Bus library or a second process that lives beside it, the signal `PrepareForSleep`, a new lock after each
     wake-up, and an answer to a lock that is refused. All of that would run on every PC's way to sleep, and it cannot be judged without a VM that sleeps.
  2. `systemd-inhibit` around the whole program. The lock would never be given back, so each sleep would come five seconds later.
- **What would change it:** a PC or a VM on which a new device keeps a driver for a moment after such a sleep. The VM cases do not look for that yet.

### D-225

**0.1.9 keeps the Bazzite base of 0.1.8; the newer base is the first work for 0.1.10 (2026-12-22)**

- **Status:** accepted.
- **Context:** `lab/bases.sh` pins Bazzite 45.20261207 (kernel 7.3.6-ogc4.1, GRUB 2.12-83). Bazzite's current stable, 45.20261221, has
  kernel 7.3.9-ogc1.1 and GRUB 2.12-84.fc45, which fixes 16 published flaws that are reachable under Secure Boot
  ([D-183](#d-183)); shim is 16.1-7 in both ([record](../evidence/boot-loaders/bases-2026-12-22.txt)). The notes and the hand-off of 0.1.9 expected 2.12-84. The build of the
  last week carries 2.12-83, because the base is pinned.
- **Decision:** 0.1.9 is released on 45.20261207. The move to 45.20261221 or a newer base starts right after, for 0.1.10, on a branch of its
  own, and reaches `dev` only when 0.1.9 is tagged: until then `dev` must be able to give the release a fix.
- **Why:**
  - A new kernel needs its own tables before a release may name it ([D-127](#d-127)): the words it looks up, its initcalls, and a sweep that boots
    it once per word. The base's files, keys and rules are compared first ([how it was done for 0.1.8](../evidence/M4/0.1.8/base/README.md)).
  - Everything seen in VMs for 0.1.9 (the pinned start, the count of starts, updates, power cuts) was seen on kernel 7.3.6. With another kernel
    and another GRUB it would have to be seen again.
  - 0.1.9 makes no PC worse: every 0.1.8 has GRUB 2.12-83. It does carry the change that lets a new GRUB reach PCs without Microsoft's 2023
    certificate ([D-217](#d-217)), so 0.1.10's GRUB reaches them.
    *Later (E-500, the same day):* not by that change alone. The newer base's own record named the old GRUB, so no PC would have taken the new one; the build now
    corrects the record ([D-230](#d-230)).
- **Rejected alternatives:**
  1. Move to 45.20261221 now and delay 0.1.9: PCs would wait longer for the fixes that 0.1.9 has, among them updates that are lost and starts that do not end well.
  2. Take only GRUB from the newer base: TGOS would ship a mix that neither Bazzite nor Fedora ships and tests, and rpm's list of files in the image would no longer be true.
- **Consequences:**
  - SB-5 warns on every PC with 0.1.9, as the notes say. The verdict does not change.
  - The flaws in GRUB need a crafted file on the disk that GRUB reads, so they matter to whoever already has root on the PC, or the disk. What such a person can
    do with them against TGOS's checks stands in the [threat model](threat-model.md) (R10).
  - The kernel's fixes between 7.3.6 and 7.3.9 were not read one by one. When one of them closes a hole that a program without root can use, 0.1.10 becomes urgent.
    *Later (E-478, the same day):* this has happened. 7.3.9 fixes CVE-2026-145930, with which a program without root becomes root, and a program that does it is public ([KI-261](known-issues.md)).
    0.1.9 keeps its base and closes the way to that module ([D-220](#d-220)); 0.1.10 is urgent.

### D-226

**0.1.9 is released with the slow minutes of its first start; its first real PC says whether `stable` may move (2026-12-22)**

- **Status:** accepted.
- **Context:** once, two minutes into the first start after the update, a program in the background gives every file of the system
  fs-verity ([D-115](#d-115), E-263). In the release run's VM this made everything that writes to the disk slow, and one security test got no answer
  for 20 s. Measured on its own (E-490, VIRTUAL): the work took 631 s (in the suite's second run about 13 minutes), a login meanwhile 3.2 s at the median and 45.8 s at worst, against 0.24 s without it.
  An earlier VM, freshly installed, took 131 s (E-269). No real PC has run it.
- **Decision:** the tag does not wait for a change. The development PC's first start of the published 0.1.9 ([D-140](#d-140)) is also the first
  measurement on real hardware: the unit's lines (`journalctl -b -u tgos-verity-migrate`: when it began and ended, and how long it waited for its syncs).
  `stable` does not move if that start shows the VM's slowness, that is, if the work takes more than five minutes or a sync takes more than a second at the average.
- **Why:**
  - It happens once on a PC. Nothing fails, nothing is lost, and a restart in the middle of it is safe (VIRTUAL: E-231 step 10, [D-214](#d-214)).
    *Later (E-508):* a restart in the middle of it was not safe on btrfs: in 2 of 64 restarts in VMs the kernel made the file system read-only, and the update that was waiting was lost ([KI-284](known-issues.md)). Fixed in 0.1.10.
  - The VM's disk is a file on another btrfs and tells the kernel that it is a spinning disk, so each sync costs far more than an NVMe SSD's. How much more is not known **[UNTESTED]**.
  - A change to the walk is a change to the image: a new candidate, and the whole run again. The fixes that wait in 0.1.9 (KI-254, [KI-261](known-issues.md)) matter more than some slow minutes.
- **Rejected alternatives:**
  1. Take the pacing of E-269 out before the release. Without it the work was shorter, but up to 445 MB of written data then waited at once, and one switch of the power profile took 18.6 s.
  2. Do the work during the start, before the login. The start would take those minutes, and E-231 step 8b saw other parts of the start fail meanwhile.
- **Consequences:** the release notes and [KI-270](known-issues.md) say it. A gentler walk is work for 0.1.10.
- **Seen on the development PC (2026-12-22, PHYSICAL, E-492, [record](../evidence/M5/0.1.9/real-pc/README.md)):** the work took 35.4 s, and its 65 syncs 0.109 s at the average. Both are within the limits.
- **Evidence:** E-490, [record](../evidence/fixes/verity-pacing/vm-update-path/README.md); E-492.

### D-230

**The build has bootupd write its record again when the base's record does not name the base's own boot loader (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-500). UNIT with the base's own programs; VIRTUAL from 0.1.8 to a build with this change, with both of Microsoft's certificates and with only the 2011 ones; PHYSICAL for the first half: the development PC took GRUB 2.12-84 at its first start of 0.1.10 (E-497), and a start from it was not seen on a PC yet. It makes one exception to [INV-17](security-invariants.md#inv-17).
- **Context:** Bazzite 45.20261221 carries GRUB 2.12-84 with 16 security fixes, and that is one of the two reasons for 0.1.10. But `/usr/lib/bootupd/updates/EFI.json` in the same image names 2.12-83:
  Fedora's image build writes the file, and Universal Blue's image between Fedora's and Bazzite's then installs `grub2-tools-extra`, which brought the newer GRUB along (inferred from the rpm database, where all of them have one transaction; [draft of a report](upstream/universal-blue-bootupd-record.md)). bootupd 0.3.2 compares only this record with its note about the PC (`can_upgrade_to`
  in its source), never the files. So every PC would hear "At latest version" and keep the old GRUB ([KI-275](known-issues.md)). A test of the image, which has the new GRUB, does not show it.
- **Decision:**
  1. `image/build/bootupd-record.py` reads the versions from the folders `/usr/lib/efi/<component>/<version>` and from the package that owns `grub2-install`. If a record says something else, it runs
     `bootupctl backend generate-update-metadata`, the command that made the record in the first place, with the build date of the newest of these packages, so that two builds give the same bytes.
  2. It stops the build if a record is still wrong, if anything but the two records changed below `/usr/lib/modules`, `/usr/lib/efi`, `/usr/lib/bootupd`, `/usr/lib/ostree-boot` and `/boot` (content, mode, owner,
     folders and links), or if the base chose another boot loader for its users (`default-bootloader`), which the command would forget.
  3. The build takes the first digest of those folders before it, without the two records, and a digest of the records after it. Both have to be the same at the end of the build. `lab/release_judge.py` wants the
     program's line that the records are right, with the versions of the shim and the GRUB that the check of the boot files read from the image.
  4. A base whose records are right is left as it is.
- **Rejected alternatives:**
  1. Wait until Universal Blue repairs it. The fix would then come with some later base, and nobody would notice if it did not.
  2. Write the versions into the two files ourselves. Then TGOS states what bootupd should find out.
  3. Have `tgos-boot-loader-update` on the PC compare the files. It would have to do bootupd's work with the EFI partition by itself, in the one place where a mistake leaves a PC that does not start.
  4. `bootupctl update` with force, at every start: it writes to the EFI partition every time.
- **Consequences:**
  - The two records are no program, no key and no code, and nothing measures them. shim, GRUB and the kernel stay the base's, byte for byte.
  - A PC should take the new GRUB at its first start of 0.1.10, by the ways of [D-217](#d-217), and measures it from the next start on.
  - Whoever changes the base sees in the build's `bootupd-record.txt` whether it was needed, and `lab/compare-bases` says it before the build.
- **Evidence:** E-500, [output with the base's own programs](../evidence/M4/0.1.10/base/bootupd-record.txt), `tests/test_bootupd_record.py`, the VM cases `a-new-grub-with-the-update` and `a-new-grub-with-the-update-and-the-2011-certificates`.

### D-231

**Every program that runs with root's rights for whoever starts it is on a list that was read (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-500); UNIT. **[UNTESTED]** on a PC.
- **Context:** a setuid program runs as root whoever starts it, so a flaw in one gives any program root, and some hand out rights by design. The base of 0.1.10 brings two new ones, as needs of other
  packages. `spice-client-glib-usb-acl-helper` gives the person at the screen write access to any USB device, without a password and without a look at what it is. Any of their programs could
  ask it for the keyboard's USB node, which `72-tgos-input-access.rules` had just taken away ([D-075](#d-075), [KI-83](known-issues.md)), or for a disk or a security key. `ksu` is Kerberos' `su`.
  Neither the build nor the comparison of the bases looked at such programs.
- **Decision:**
  1. `image/build/root-programs.py` holds the setuid and setgid programs and the programs with file capabilities that were read, each with its mode, its owner and group, its capabilities and the reason why it stays.
     Whatever differs from the list stops the build, a right that is gone too, and so does a program whose rights cannot be read. The image check asks the same of the finished image (`--check`), and
     `lab/release_judge.py` wants its line.
  2. The two new ones lose the setuid bit. The programs stay, so nothing that needs their packages breaks.
  3. `99-tgos-hori-keyboard.rules` closes the keyboard and the mouse that the driver of HORI's truck wheel makes, by what they are and not only by their names. The build also takes one word out of the base's
     own rule: `keymap`, the driver's setting that says what key a button of the wheel types. The wheel and its other settings stay open to games as before. `udev-check.py` stops the build when the
     base's rule opens a setting or runs a program that nobody has read.
- **Rejected alternatives:**
  1. A polkit rule that refuses the SPICE helper's question. It would still be one more program that runs as root.
  2. Removing the packages. KDE's remote desktop client is linked against the SPICE library.
  3. Taking the bit from more of the old programs in the same step. Each of them has users (`sudo`, `mount`, containers without root); that needs its own look. The NVIDIA edition has two of its own, `nvidia-modprobe` and `Xorg.wrap`, which were in the base of 0.1.8 too.
  4. A rule of TGOS that closes `keymap` again after the base's rule opened it. Between the two a program that keeps trying gets the file open, and keeps it (seen by a reviewer with the same
     commands on ordinary files, 20 of 20 times).
- **Consequences:**
  - KDE's remote desktop client cannot hand a USB device of this PC to a virtual machine over SPICE. The client of the base before had no SPICE, so nobody loses it.
  - `ksu` works only for root. Nobody is known to use it on a gaming PC.
  - Giving a button of HORI's wheel another key needs `sudo` now.
  - A new base stops the build more often, also at a change that is harmless. Somebody then reads it and changes the list.
  - A person can still type into the session by other ways that games need, `/dev/uinput` among them (KI-83).
- **Evidence:** E-500, `tests/test_root_programs.py`, `tests/test_input_access.py`, [udev's answers with and without the rule](../evidence/M4/0.1.10/base/hori-nodes.txt).

### D-232

**The base's rule that keeps HDMI and DisplayPort sound awake stays (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-500). Read, and seen with WirePlumber on a made-up output (UNIT); not heard on a PC.
- **Context:** the base of 0.1.10 has a new file, `/usr/share/wireplumber/wireplumber.conf.d/51-disable-suspension.conf`: outputs with "hdmi" in their name are never put to sleep, so that TVs and receivers do not
  swallow the first seconds of a sound. [D-145](#d-145) had left HDMI out, because the kernel keeps a graphics card powered while its sound part is awake, and whether that is good is open ([KI-81](known-issues.md)).
- **Decision:** TGOS keeps the rule.
- **Why:** it cures something that people hear. Bazzite ships it to all its users, so a fault would be noticed and repaired there. What speaks against it is only power, which nobody measured. And for the
  open question of KI-81, a card that stays powered cannot miss the monitor's return; that is inferred, not seen.
- **Rejected alternative:** a TGOS file that sets the timeout back to 5 seconds. It works (tried with the base's WirePlumber on a made-up output), and a person can write it for themselves
  ([item 18](linux-annoyances.md#18-a-pop-when-sound-starts-after-a-pause)).
- **Consequences:** a graphics card may draw more power while the monitor sleeps, after a sound was played on it. A test of KI-81 on a PC has to look at `power/runtime_status` of the card with this in mind.
- **Evidence:** E-500, [what was read](../evidence/M4/0.1.10/base/reviews.md).

### D-233

**0.1.10 is made on Bazzite 45.20261221 now, with three known costs (2026-12-22)**

- **Status:** accepted. Looked at again before the tag: a newer stable Bazzite whose kernel has the two things below is taken instead if one exists then.
- **Context:** 45.20261221 has the fixes that 0.1.10 is for: kernel 7.3.9 against "Dirty Wrap", whose exploit is public, and GRUB 2.12-84. Reading the rest of it found three costs: some ASUS boards freeze at
  the start with any kernel from 7.3.7 on ([KI-276](known-issues.md)); the driver for Fanatec wheels is missing ([KI-277](known-issues.md)); and 7.3.10, which no Bazzite has, fixes more flaws that a program without
  root can reach ([KI-278](known-issues.md)).
- **Decision:**
  1. 0.1.10 is made on this base and does not wait.
  2. Its notes name the boards at the top, with the way to stay on 0.1.9, and the Fanatec wheels below it.
  3. The next base is the first stable Bazzite whose kernel has both: the change to the USB controllers taken back (`b8aedefa151e`), and the fixes of 7.3.10. It is not tied to the number 7.3.10,
     which still has the freeze. Before it is pinned, its change log is read for `tun` (6.18.70 took such a change back), and its packages for `hid-fanatecff`.
- **Why:** 0.1.9 closes the way to "Dirty Wrap" only where no network card needs the module `tls`, and it leaves GRUB's flaws open everywhere. The freeze is reported for four models of ASUS boards; how many others it
  concerns is not known. It leaves a way back in the boot menu. The flaws of KI-278 are in 0.1.8 and 0.1.9 too, so waiting does not protect from them.
- **Rejected alternatives:**
  1. Wait for a Bazzite with 7.3.10 or later. Its date is not known, and 7.3.10 itself still freezes on those boards.
  2. A kernel of TGOS's own with the change taken back. It would need a key of TGOS's own in the boot chain ([INV-17](security-invariants.md#inv-17), [D-002](#d-002)).
  3. The Fanatec driver from the old base. Its module is made for kernel 7.3.6, and a new kernel refuses it. One of our own would have no signature that the kernel accepts.
  4. Hold the update back on the boards that freeze. The programs that decide it are those of the old version, which is already on the PCs.
  5. A kernel parameter that leaves the step out. None does (`drivers/usb/host/pci-quirks.c` of 7.3.9, read): the function has no switch. `initcall_blacklist=pci_apply_final_quirks` would leave out all the late
     corrections for PCI devices with it, on every PC, because an image cannot set a parameter for some boards only.
- **Consequences:** the notes carry more warnings than usual. A person with such a board who does not read them finds a dark screen. If the update came from 0.1.8, they have to choose the previous version in the boot menu at
  every start until they run `hold`. If it came from 0.1.9, the PC should go back after four such starts, and does the same again with each later version that has this kernel.
- **Evidence:** E-500, [what was read](../evidence/M4/0.1.10/base/reviews.md).

### D-234

**greenboot's health check starts after TuneD, so that TuneD does not wait for the lock of greenboot's way back (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-501). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** when GRUB has gone back to the previous version, greenboot's check runs `bootc rollback`, so that this version stays. In VMs that held ostree's lock for 18 to 66 s, longest where a power cut had come
  within about 16 s of the restart; ostree then seems to have more to clean up (inferred). TuneD starts at the same time and asks bootc for its kernel arguments (`bootc loader-entries set-options-for-source`, at every
  start), which waits for the same lock. systemd had given up on TuneD in 12 of 20 such starts, all after power cuts. By the units' order the login waits for `bazzite-hardware-setup.service`, and that for TuneD
  ([KI-281](known-issues.md)). So whoever just had a failed update waits longest.
- **Decision:** a drop-in of `greenboot-healthcheck.service` (`30-tgos-after-tuned.conf`) with one line, `After=tuned.service`. TuneD then has the lock first and is done after one to three seconds. The check does not need TuneD, and runs
  also when TuneD fails, is switched off or is not there. The build stops if the base has no `tuned.service`, because systemd would ignore the line without a word.
- **Rejected alternatives:**
  1. More time for TuneD (`TimeoutStartSec=`). It would not fail any more, and the login would wait for the whole way back.
  2. The way back later, after the login. greenboot's own program does it, and until it is written the failed version is still the first in the boot menu.
  3. Leave it, because the next start is as always. It is one line, and it concerns the moment in which a person looks whether the PC still works.
- **Consequences:**
  - The check begins one to three seconds later at an ordinary start, as long as TuneD needs. Through TuneD it now also comes after `polkit.service`. If TuneD hangs, the check waits until systemd has ended it: 45 s, then up to
    15 s after each of three signals. A start that is switched off before the check has passed counts as a failed one ([D-176](#d-176)).
  - The login comes while the way back still works on the disk. By ostree's current source (not compared with the version in the base) the boot menu is written first, and the long part is the cleaning up after it. VIRTUAL: a PC was switched off 0, 2, 5, 10 and 20 s
    after that login, five times in all. Each next start went straight into the version before, and that one stayed the first in the boot menu. How far the way back had come at each cut was not recorded.
  - With a TuneD profile of one's own that sets kernel arguments (`cmdline`; none that TGOS or Bazzite chooses does), TuneD now always writes them before the way back, where it was chance before **[UNTESTED]**.
- **Evidence:** E-501, [the old base](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update-old-base.txt), [the new base without the change](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update.txt) and [an earlier run on it](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update-first-run.txt), [with it](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update-after-tuned.txt), [with it and the times](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update-after-tuned-with-times.txt), [the old base beside that](../evidence/M4/0.1.10/base/vm/cuts-with-a-broken-update-old-base-with-times.txt), [switched off at the login](../evidence/M4/0.1.10/base/vm/switched-off-at-the-login-after-the-way-back.txt),
  `tests/test_unfinalized_trigger.py`, `tests/test_edge_cases_lab.py`; the build's check for ordering cycles. An independent review tried the order on both bases and found no start in which the check would not run.

### D-238

**The walk that gives files fs-verity goes by inode, rests after each sync and fits its portions to the disk (2026-12-22)**

- **Status:** accepted, for the version after 0.1.9 (E-487). VIRTUAL; **[UNTESTED]** on a PC.
- **Context:** `tgos-verity-migrate` gives every file of an updated system fs-verity ([D-115](#d-115)). Since E-269 it syncs its filesystem after every 64 MiB. In the release run of 0.1.9 (E-490, [KI-270](known-issues.md)) those syncs took 546 of
  the walk's 631 s, and every `fsync` of another program waited behind them: a login took 3.2 s at the median and 45.8 s at worst.
- **Decision:** the walk goes through the files in the order of their inodes, beside which btrfs keeps the Merkle trees, and not of their names, which are hashes. After each sync it rests as long as the sync took, 20 s at most. Its portions begin at
  8 MiB, the smallest. They double, up to 64 MiB, after a sync of its own data that took less than a quarter of a second, and shrink in the measure in which one took longer than half a second. (That they grow and shrink is UNIT: in the VMs they stayed at 8 MiB.)
- **Rejected alternatives and why:**
  1. Smaller portions alone. The syncs would be shorter, but they would follow each other as closely as before. Rests with the fixed 64 MiB: each single sync would hold others up as long as before.
  2. No syncs. Then the filesystem writes all of it at a moment of its own choice. E-231 saw up to 445 MB waiting that way, and a change of the power profile that took 18.6 s.
  3. A limit for the unit: bytes a second (`IOWriteBandwidthMax`), a weight (`IOWeight`) or a latency (`IODeviceLatencyTargetSec`). btrfs writes its trees from kernel threads, outside the unit's cgroup, and one number of bytes cannot fit an SSD and a
     hard disk.
  4. The order of the inodes inside each folder of the repository only, which needs less memory. It gained nothing in the stand-in: 1,483 against 1,494 MiB, and 160 over all folders.
  5. Walk only while nobody uses the PC. A gaming PC may have no such time, and its protected starts would stay unpinned.
- **Consequences:** the walk keeps the names and inodes of all files in memory while it runs, about 53 MiB for 200,000 files; the unit's `MemoryHigh` is 512 MiB. Until it is done a protected start is not pinned (K-11), as before.
- **Evidence:** E-487, [record](../evidence/fixes/verity-pacing/rests/README.md), `tests/test_verity_migrate.py`, the VM case `others-while-the-files-get-fs-verity`.

### D-250

**A crash while the PC is used restarts it, and a report of it is kept (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-520). UNIT (`tests/test_crash_report.py`, `tests/test_panic_restart.py`), VIRTUAL ([record](../evidence/fixes/mid-game-crashes/README.md)). Not on a PC **[UNTESTED]**.
  It changes what [D-130](#d-130) does after greenboot's check, and nothing before it.
- **Context:** after a healthy start a kernel panic left the PC on the crash screen until somebody held the power button, and nothing of it was kept. The kernel can write the end of its log into the firmware's variables (`efi_pstore`). Fedora builds
  that in and leaves it switched off (`CONFIG_EFI_VARS_PSTORE_DEFAULT_DISABLE=y`). systemd-pstore, which Fedora enables, copies such a dump at the next start and deletes it before the copy is safely on the disk (`pstore.c` of systemd 262, no fsync).
- **Decision:**
  1. **Two things together or not at all.** When greenboot's check has passed, `tgos-panic-restart-end` switches on the kernel's store and sets `kernel.panic` to 10. If one of the two cannot be had, both stay off, and a panic stops the PC as before. The
     reasons are in the journal: another store or a setting made on this PC (`pstore.`, `efi_pstore.`, `kernel.panic` in sysctl.d), less than 16 KB free in the firmware, no UEFI services, a full disk, and a restart of the system without the kernel (`systemctl soft-reboot`), after
     which nothing is armed until the next real start. An error that the kernel reported before such a restart becomes a report right after it.
  2. **Not before the check.** A dump needs the firmware's `SetVariable` inside a panic. If a firmware fails there, the PC stops. The way back to the older version ([D-135](#d-135)) must not depend on that, so nothing changes until the check has passed.
  3. **At most three times.** Each start notes on the disk that it began, and that its shutdown began. The second note has a small unit of its own, `tgos-crash-shutdown.service`, which stops before everything else, also where the
     collector failed: from the collector's own unit it came after all services had stopped, and a crash before that was told as a crash in a game. After three starts in a row that ended without a shutdown, the next one arms nothing. A power cut and a held power button count like a crash. No clock and no
     report is needed for the count. One normal shutdown or restart sets it back. The note about the shutdown is an empty file, whose name says which start and whose time says when. Behind a large download on a slow disk a new
     version of the first note missed the unit's time limit, because btrfs does not rename a file that it still writes, and an orderly shutdown counted as a crash.
  4. **The next start makes the report**, in `tgos-crash-report.service`, before systemd-pstore. It makes the dump readable for root only (efivarfs shows it to every user), writes the report with fsync, and only then deletes the dump. On a full disk the
     dump stays in the firmware for a later start, which still tells it as what it was, with the version that ran. A program that hangs is ended after 20 s; the PC starts all the same. A dump that the firmware lists and the kernel cannot read ends the automatic restarts, because the next one could be lost too.
  5. **A panic during the shutdown does not switch the PC on again.** The restart is taken back when the shutdown begins; the store stays on. In the first fraction of a second, before the note is on the disk, such a crash is told like any other.
  6. **GRUB's count is not touched.** A crash after a passed check counts nothing against a version, as before (D-135, [D-176](#d-176)). A loaded update that waits for a restart is lost with a crash; the daily update loads it again.
- **Wear and room of the firmware:** nothing is written unless the kernel crashes. A dump is the last 12 to 15 KB of the log, packed into 7 to 9 variables, 5 to 9 KB. It is deleted at the next start. The kernel keeps 5 KB of the firmware free by itself, and TGOS asks for 16 KB more.
- **Protected Gaming Mode:** kexec stays off, no kernel parameter changes, the kernel is the base's. The verdict does not look at `kernel.panic` or at the store.
- **Rejected alternatives and why:**
  1. kdump. It needs kexec, a second kernel and reserved memory. Protected Gaming Mode turns kexec off.
  2. ramoops. It needs an address in memory that survives a restart, which differs from board to board.
  3. The store on from the first moment of the start. See 2 above.
  4. The dump left to systemd-pstore. It can lose the dump, and its copy is a raw log that no player reads.
  5. `panic_on_oops` and `softlockup_panic`. The kernel survives many of these errors, and a match would end for nothing. An oops is kept and listed.
  6. `hardlockup_panic`. The lab's virtual machines have no such detector to try it with. It needs a trial on a PC first.
  7. Going back a version after repeated panics at the login. It changes what D-176 counts and needs a decision of its own ([KI-302](known-issues.md)).
  8. Repairing a running kernel in memory. Dropped on 2026-12-22: it would be an unmeasured change of the kernel that anti-cheats rely on.
- **Consequences:** a freeze, a hang of the graphics card and a power cut leave no dump. The next start then lists "This PC stopped without being shut down"; for a hang of the card [D-291](#d-291) adds a message with the driver's words. Known limits: [KI-300 to KI-304](known-issues.md).
- **Evidence:** E-520, E-521, [record](../evidence/fixes/mid-game-crashes/README.md).

### D-251

**What a player is told after a crash, and who may read what (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-520). UNIT (`tests/test_crash_notice.py`, `tests/test_crash_report.py`), VIRTUAL.
- **Context:** the end of a kernel log can hold names of programs and people, folder names, network addresses and serial numbers, and a program can write lines into it that look like the kernel's.
- **Decision:**
  1. **One notice for each crash and user.** The user unit `tgos-crash-notice.service` reads the saved reports after the login, also days later, and shows the newest crash that this user has not been told about, up to seven days old. It stays until it is closed,
     with ordinary urgency, so it does not cover a game in full screen. A click opens the page Problems ([D-255](#d-255)) as a unit of its own, because systemd ends everything in the notice's unit when its program ends. A second and later crash of the running version is told with their number, and what to look at.
     That the next crash will stop the PC is said after three starts in a row without a shutdown, and not where the system's own `kernel.panic` restarts the PC. After a login before the health check has passed, the notice waits for its end, two minutes at most: where the check fails, a crash restarts the PC.
  2. **No notice** for an error that the kernel survived when the PC was shut down normally afterwards, for a crash during the shutdown, and for a start that ended without a trace. The page Problems lists them.
  3. **The report for everyone** (`.json`, 0644) holds sentences written in TGOS and names that were checked against the list of this kernel's modules. Never a sentence of the kernel, a program's name, a number of a process, an address or the PC's name.
     A program can put its own lines into some of the kernel's messages, through line ends in a file name. All lines of one message have one level and one time, so lines of one level and time count only if every one of them has a shape that the
     kernel's reports of errors or its hardware drivers have; the first or last line of such a message never does. Messages that begin with a program's name are left out by their words.
  4. **The log for administrators** (`.txt`, 0640 root:wheel) is made from a list of allowed kinds of lines: the error, its trace, and what graphics, disk, PCIe, heat and firmware drivers said before it. Then names, serial numbers, addresses and folders are taken out once more, by the kernel's words around them, because a program can choose any name of 15 characters. **The raw log**
     (`.raw`, 0600) is for root.
  5. **No cause is claimed.** The report says what the kernel said ("the error came up in the module amdgpu") and that this does not prove the cause.
  6. The newest ten reports are kept, for 90 days at most.
- **Rejected:** taking names out of the whole log and showing the rest. A list of what to remove is never complete; the reviews found lines with Bluetooth names, hex-coded paths and program names that such a list missed. Sending a report anywhere: nothing leaves the PC.
- **Evidence:** E-520, [record](../evidence/fixes/mid-game-crashes/README.md).

### D-255

**One saved format and one page of the dashboard, Problems, for everything that went wrong (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-530). UNIT.
- **Context:** two things were wanted: a plain-English log and pop-up when a game closes because of a security check, and a saved report after a crash of the whole PC. Two programs find these out, one as the player and
  one as root. A player should not have to look in two places.
- **Decision:** both write the format `tgos-problem/1` (`src/tgos/problems.py`): one JSON file with a title, a summary and sections of plain lines, and the same as text beside it. The player's reports lie in `~/.local/state/tgos/problems` (the newest
  50, readable by the player alone), root's in `/var/lib/tgos/problems`. Each folder takes only its own writer's kind (a game that quit, a crash of the PC), with a time between 2020 and tomorrow, and the page names the writer. The dashboard's page Problems and `tgos why --list` show both, newest first. A report of root counts only if the folder and the file belong to root and nobody else can
  write them, as with `/run/tgos/status.json`. Every text in a report is data: it is made printable and cut before it is shown, and nothing in it is opened or run.
- **Rejected alternatives and why:**
  1. The journal alone. A player does not read it, and it is not kept for long.
  2. Reports in a folder that every program can write, so that root's program can put the player's there too. Then a game could write a report in root's name.
  3. A page of its own for each kind. Nobody knows beforehand whether the game or the PC was at fault.
- **Consequences:** a new kind of report needs a word in the list of its writer (`KINDS_OF_USER`, `KINDS_OF_ROOT`). The third kind is a stop of the graphics card, written as the player ([D-291](#d-291)). The page shows what this person played, so the release run's pictures leave it out.
- **Evidence:** E-530, `tests/test_problems.py`, `tests/test_dashboard_window.py`.

### D-256

**Why a game closed is read from log files after its end (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-530). UNIT.
- **Context:** an anti-cheat watches for programs that look into the game. Vendors object to reading or changing a game's memory, to code loaded into it and to made-up input. None of them says in writing that reading its log files is harmless, so
  that is an inference, and the way to be safe is to do as little as possible.
- **Decision:** `tgos-game-watch.service` reads only the lines that Steam and the Epic Games Launcher add to their own logs. When one says that a game has ended, `tgos-game-check@.service` reads the anti-cheat's log, Fortnite's own log, the launchers' logs, systemd's
  list of crashes, TGOS's own result and the names of the files in the game's folder. Both run as the player, without root and without network. No process of a game, a launcher or an anti-cheat is opened: no `/proc/<pid>`, no signal, no trace, nothing
  preloaded, no window read. `test_it_never_touches_a_process` holds the code to it.
  **What it reads is bounded**, because it runs beside a game and must never cost the player the game. Of a log the last 2 MiB are read. `journalctl` picks the records itself: one message id, the player's own account only, the time of the game only and at most a day of it, the
  newest 200, five fields. Its output is read as a stream, at most 1 MiB and 20 seconds, and then `journalctl` is ended. If something was left out and no crash was found, the report says that the crashes could not be read, not that there were none.
  While a game runs, the watcher also listens to the kernel's own log, for a graphics card that stops answering ([D-291](#d-291)). That is no look into the game either.
  Both units have a `MemoryMax`, and `tgos why` sets itself a limit of 512 MiB, also in a terminal. `test_a_journal_of_any_size_takes_no_more_memory` runs it against stand-ins for `journalctl` that print without end.
- **Rejected alternatives and why:**
  1. A wrapper in Steam's launch options, or a preloaded library, that sees the exit code and the messages. It would sit between the launcher and the anti-cheat, and it is what cheats do too.
  2. Watching the processes (`/proc`, a kernel tracepoint, the audit system). It needs root or looks at the anti-cheat while it runs.
  3. Reading the text of the game's message box from the screen. It would be the best source for a game that says why, and it needs a picture of the game's window.
- **Consequences:** a game that says why only in its own window stays "TGOS does not know". Games started outside Steam and Epic's launcher are not watched ([KI-305](known-issues.md)).
- **Evidence:** E-530, [record](../evidence/why-game-quit/README.md).

### D-257

**The explanation says how it knows (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-530). UNIT.
- **Context:** the example that the work began with is Call of Duty, which closes on Linux without a word. The game makes its own checks and tells nobody their results. TGOS has a list of its own checks. Put side by side without a word, a player would read them as the
  game's, and a failed one as the reason.
- **Decision:** every report has one reason, and names its source: **written down** (the anti-cheat's or the game's own words, quoted), **found** (Epic's launcher wrote what Easy Anti-Cheat misses on this PC; that the game closed because of it is
  likely), **known** (the game list says that the game has no Linux path), **likely** (something that Epic publishes for Easy Anti-Cheat on Linux is missing here), **recorded** (systemd has a crash of the game, or the launcher
  wrote an error code) or **not known**. They are asked in this order: a missing tool of Steam's that the anti-cheat needs (likely), written down, stopped from outside, recorded crash, a program that could not be started, found, likely, known, error code, not known.
  1. A recorded crash leads, because it is a fact. What else would keep the game out is named beside it, but not after hours of play, and not if the anti-cheat had let the game in. A program that could not be started at all (code 126 or 127 at once) was refused by nobody.
  2. The PC's checks are a likely reason only for a game whose publisher has opened it for Linux with Easy Anti-Cheat Linux v2, only for the checks that Epic publishes (never TGOS's own K-6, PM-2 and K-10), and not when Easy Anti-Cheat's log says that it
     was loaded. What Epic's launcher looks at itself and finds in order is no reason either; it does not look at the added Secure Boot keys, for example, so those stay one. A check that only follows from another failed one is no reason of its own. In a virtual machine the machine itself is named, and "play it on a real PC" is the only step.
     The steps never repair what only TGOS asks for: no vendor asks for it, so the repair would help with no game. *(Corrected on 2026-12-23: this said that what helps with K-10 ends the disk's unlocking through the TPM. It does not, because the release's own initramfs opens such a disk too, E-547 and [KI-135](known-issues.md).)*
  3. TGOS's checks follow under "Security checks of this PC", the failed ones first, with the sentence that they are TGOS's and that the game did not tell its own results. A check that did not pass only because another one failed (without Secure Boot
     or the TPM) is shown as "not proven", with that reason, and counted apart. One that failed on evidence of its own stays a failure with its own advice, an added Secure Boot key also while Secure Boot is off: after a reset of the firmware the TPM, Secure Boot and the IOMMU are off together, and each has to be turned on. A pass with a warning says so.
     If there is no result, the report says why: the PC was restarted since then, or TGOS has not measured this start of the PC.
  4. A message number of Easy Anti-Cheat gets a meaning only if reports show one ([table](../evidence/why-game-quit/README.md#what-the-numbers-of-easy-anti-cheats-launcher-mean)). If a number leaves the reason open (206, 210, an unknown one), what the game list, Epic's launcher or TGOS's checks know is named as the most likely reason. An exit code gets none beyond "could not be started", "ended from outside" and the usual
     128 plus signal. A check's advice is never cut: its last sentence can be the warning about BitLocker.
  5. A game that has a part without anti-cheat (`offline_play` in the game list: GTA V's story mode) is not called closed.
  6. A notice comes when the game's end is worth one: for what was written down, in the first five minutes (Epic's servers' answer: always); for a likely or known reason, a crash or an error of a game with an anti-cheat, in the first two minutes; for no reason at all in the
     first minute, and only for a game with an anti-cheat. The third start in a row that ends within five minutes counts like one that ends in the first minute, whatever the reason. A report is saved for an end in the first five minutes that has a reason, for one without a reason
     where the last sentence but one applies, and for a later crash of a game with an anti-cheat; `tgos why` also explains what is not saved. A game that was stopped from outside (Steam's Stop button) gets neither. A crash of a game without an anti-cheat gets a report and no notice.
     The watcher waits six seconds after an end. If the same game runs again by then, nothing is told about the start before, and it does not count: whoever presses Play again and again is told after the last try. After three short starts of one game in ten minutes, or six of all games,
     the next one is told only when its game has stayed closed for a minute: a restart loop never does, and somebody who gives up is still told. Starts that are hardly ever told (stopped, or longer than five minutes) do not count.
  7. A message, a crash record or a result is used only for the start that it belongs to, and a message or a crash record only for the account that it belongs to ([D-378](#d-378)). The order of the starts comes from the log, not from the clock, which can be changed while the PC runs; between two logs of Epic's launcher only the clock can tell, and a time in the future counts as
     written before the clock was corrected. A crash counts by the time of the crash, not by that of its record, which comes later. If a process crashed well before the end of a short start, the report says both and that TGOS cannot tell whether the crash ended the game.
- **Rejected alternatives and why:**
  1. Name the failed checks as the reason whenever one fails. For a game that runs on Windows only it would send the player into the firmware for nothing.
  2. Stay silent unless the reason is proven. For Call of Duty nothing is ever written down, so the example that this began with would get no answer.
  3. Notices for every game that closes early. Most of those are closed by the player.
- **Consequences:** a wrong entry in the game list gives a wrong likely reason; the report says when the entry was last checked. `ujust tgos-why notices-off` or the page's button stops the notices; the reports stay.
- **Evidence:** E-530, `tests/test_why_game.py`, [every sentence in examples](../evidence/why-game-quit/examples.md).

### D-258

**Checks that do not count, and a PC without a verifier, are shown in plain words (2026-12-22)**

- **Status:** accepted, for the version after 0.1.10 (E-531). UNIT; the three pages were drawn with real GTK 4.14 in a container, with made-up results.
- **Context:** two pictures of 0.1.9's dashboard on the development PC show K-11 as a red FAIL, K-13 UNKNOWN and SB-5 WARNING, each "shown, not counted", and the page Attestation with a large yellow "UNAUTHENTICATED" on a PC that never had a
  verifier. A player reads both as a fault of the PC.
- **Decision:**
  1. K-11, K-12, K-13 and SB-5 start with a title and a text in plain words: what the check is, that it does not change the PC's result, and what to do. They carry DOES NOT COUNT. The check's own title, status, text and basis are one click below. The
     Overview lists them under "Good to know", below the failed checks.
  2. K-11 and K-13 are grey ("NOT PROVEN YET") only when nothing but the missing lab run of this version keeps them open: the policy engine says so itself in the evidence (`only_unproven`), and the dashboard matches no text. K-11 is an amber note when the
     system's files have no fs-verity yet and nothing else is wrong (`only_unsealed`), as on the first start of every new version; the note says where to look if it is still there after two more restarts, because sealing can also stop for good. Any other problem beside these keeps the red FAIL.
     On a PC with a remote check, a K-13 whose record does not show the IOMMU and the BPF LSM does not say that nothing depends on it: since [D-331](#d-331) a verifier takes these two from the record (E-735).
  3. SB-5's missing fixes stay an amber note: it is a real gap.
  4. With no `VERIFIER_URL`, no `VERIFIER_PUBLIC_KEY` and no fault in `attestation.conf`, the page Attestation says in grey that no remote check is set up and that this is normal. A saved result that nobody can authenticate is called unused, and its verdict
     is not shown. Once either value is set, UNAUTHENTICATED stays as it was, and a result with a broken signature is a failure on every PC.
- **What does not change:** the status of every check, the verdict, the exit codes of `tgos`, and what a verifier counts. `tgos status --json` and a verifier's result get two new keys in the evidence of K-11 and one in K-13's.
- **Rejected:** hiding the four checks (SB-5 is a real gap, and K-11 is how a tester sees that pinning works). Grey for every K-11 failure on a version without the mark: another problem beside it, such as a PCR 11 log that does not fit, would be hidden (found by
  the review of the first wording).
- **Evidence:** E-531, `tests/test_dashboard_plain.py`.

### D-345

**In Protected Gaming Mode no program reads another one's memory, an administrator's program included (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-670, E-671). VIRTUAL: the base's own kernel in a small VM, and a whole system with Steam's client, Proton and Easy Anti-Cheat's service. Not on a real PC.
- **Context:** one of the ways in which our proof can be fooled was an administrator who looks into the game. The rule against it (`kernel.yama.ptrace_scope=1`, [D-006](#d-006)) holds only programs without special rights, an administrator can switch it off for everybody, and a remote verifier's
  `met` stays. While we worked on it we found that the rule does not hold for a game in a container either, for no program of the same person ([KI-385](known-issues.md)). That a program of root cannot be held back by the kernel's own settings is known: at 2 and 3 Yama asks root too or refuses
  everybody, and both break Wine.
- **Decision:**
  1. The initramfs of a start in Protected Gaming Mode puts small programs into the kernel (BPF LSM, on the group of processes that holds all others). They refuse every access to another program's memory which Yama's own rule for programs without rights would refuse, whoever asks and whatever Yama's setting says
     later. Allowed stay: a program that started the other one, one that the other one named (Wine's server), and one that traces it already; and only within one account. Questions that show no more than a program's start, its map and its open files stay as they were.
  2. They also refuse to be taken out, and refuse a program beside them that could change their answer. (A fourth refuses debugfs: [D-348](#d-348).) They hold until the PC is off. There is no setting that opens them: General Mode is the way out.
  3. The initramfs tries the guard and measures the answer: the start's word is `tgos-posture:v3`, with the field `guard=on` or `guard=off` at its end. `off` fails **PM-2**, which counts, wherever the word is trusted ([D-219](#d-219)'s rule). `on` alone never makes a pass of anything.
  4. If the guard cannot be put in, the start goes on, and the word says so. A PC that does not start is worse than one that says honestly what it lacks.
  5. The instructions are made in the build from the kernel's own description of its types (`image/build/memory-guard.py`), with the assembler that `tgos-kernel-guards` has. A kernel whose types do not fit stops the build. The loader is a small program in C, because the initramfs has no Python.
- **Rejected alternatives and why:**
  1. `ptrace_scope` 2 or 3. They break Wine (E-029), and root ignores 2.
  2. Protecting only the game. Nothing in Linux says which process is the game: Steam starts a chain of programs, and a cheat would run beside a game that was not recognised. Holding for every process has no such hole, and it costs a debugger its `sudo`.
  3. A watching service that looks for readers and reports them. An administrator stops it, and it sees a read after it happened.
  4. Taking root the right `CAP_SYS_PTRACE` for the whole start, as [D-015](#d-015) does with `CAP_SYS_RAWIO`. systemd, `systemd-coredump` and containers need it for the questions that stay allowed, and it would not close the way into a game in a container.
  5. An SELinux rule. Root changes SELinux's policy or switches it off, and the kernel does not refuse that.
  6. A guard in the installed system in place of the initramfs. An administrator would start a program before it, or keep it from starting, and the measured word could not say so.
  7. A signed policy that a verifier compares (`TGOS-BPF-1` in its full form). It needs a program that watches every load of BPF, for schedulers and systemd's own programs too. The initramfs is measured already, and it has the guard in it.
- **Consequences:** a debugger does not attach to a running program in Protected Gaming Mode, with `sudo` neither. Nor do tools that read a running game. A verifier of 0.1.9 or 0.1.10 does not know version 3 of the word: its K-13 says `unknown`, which does not count. No program of the kind "LSM on a cgroup" can be taken out
  before the next start, whoever put it in; nothing in the image uses that kind. What an administrator can still do is in [D-346](#d-346).
- **Evidence:** E-670, E-671, [record](../evidence/fixes/memory-guard/README.md), `tests/test_memory_guard.py`, `tests/test_measured_state.py`, `lab/memory-guard-vm.py`, the VM cases `memory-of-games` and `windows-games-and-the-guard-of-the-memory`.

### D-346

**What the guard of the memory leaves open to an administrator, and why (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10.
- **Context:** [D-345](#d-345) closes the direct ways. Whoever owns the PC has others. We say which, because a verifier's yes must not be read as "nobody can look into the game".
- **Decision:** these ways stay open, and [the record](../evidence/fixes/memory-guard/README.md#what-an-administrator-can-still-do) lists them in plain words:
  1. **Programs of root in the kernel (BPF), and the kernel's tracing tools.** Refusing them would refuse Easy Anti-Cheat for Linux itself, systemd's own programs and the schedulers of the system. A list of allowed ones would have to know each version of Easy Anti-Cheat's programs, which only Epic knows; a mistake in
     it locks the anti-cheat out. An anti-cheat can read the kernel's list of loaded programs, and is in the better place to judge it.
  2. **Memory that the kernel has moved** to swap memory (the PC's own, in zram, too) or into a crash report. Without swap memory games end on PCs with little memory ([KI-325](known-issues.md)), and crash reports have to work.
  3. **Whoever starts the game**, and what is loaded into it. A rule against it would refuse Steam and Proton.
  4. **The service `easyanticheat_eos.service`**, by its name alone, for root. Whether Easy Anti-Cheat's service reads the game's memory from outside is not published. We do not take the program apart to find out, so it is let through. Another service can take the name. Tying the exception to the file's digest would lock out
     each new version of it.
  5. **General Mode**, in which the verdict is `not_met`.
- **Rejected:** saying only that memory is protected. That would be more than was shown.
- **Consequences:** where the guard is in, the ordinary ways into a game's memory are closed for every account of the PC until the next start. That does not say that nobody looks; the anti-cheat has to watch the other ways, as it does on Windows. The verdict `met` alone does not say that the guard is in: a start of
  0.1.9 or 0.1.10 has none and still gives `met`. A verifier that wants it looks at `memory_guard` in K-13's facts, or accepts only versions with the guard.

### D-347

**Only a debugger writes to read-only memory through `/proc/PID/mem` in Protected Gaming Mode (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-672). VIRTUAL: on the base's own kernel in a small VM a program no longer writes to its own read-only memory, and an attached debugger does. Proton's five tests pass with it.
- **Context:** a program that may write to a process's memory through `/proc/PID/mem` can also change what is marked read-only there, for example code. Linux 7.1 made it a choice and set `ptrace`: only a debugger that is attached may. Bazzite's kernel is built with `always`. [D-222](#d-222) left the word out, because nobody had tried it
  with Proton and a debugger.
- **Decision:** `proc_mem.force_override=ptrace` stands on the kernel command line of Protected Gaming Mode, in `data/protected-kargs.conf`, and is measured with it.
- **Rejected alternatives and why:** `never`: it takes the way from debuggers too, and a breakpoint could not be set through that file. In General Mode as well: the command line there is Bazzite's own, and a kernel setting that can be changed later does not exist for it.
- **Consequences:** a program that changes its own code through `/proc/self/mem` gets an error in Protected Gaming Mode. No program that we tried does. The word does not make a memory unreadable, and a debugger that a program started is not held back.
- **Evidence:** E-672, [record](../evidence/fixes/memory-guard/README.md).

### D-348

**Nobody mounts debugfs in Protected Gaming Mode (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-673). VIRTUAL: in the small VM root cannot mount it. **[UNTESTED]** with an AMD card.
- **Context:** debugfs is a folder in which drivers show their insides to root. AMD's graphics driver has two files there, `amdgpu_vram` and `amdgpu_iomem`, that show the card's memory and the memory that the card reaches, so also what a game keeps there. The lockdown of Protected Gaming Mode refuses the files of debugfs that can be
  written, not those that can only be read. The review of [D-345](#d-345) found it. Since [D-129](#d-129) systemd does not mount the folder in Protected Gaming Mode; root could still do it by hand.
- **Decision:** a fourth program of D-345's guard refuses every mount of debugfs. Its trial in the initramfs asks for one, and looks whether the first process has one already; either makes the word `guard=off`.
- **Rejected alternatives and why:**
  1. `debugfs=off` on the kernel command line. That was the first version, and the small VM took it. But then every driver that makes a folder there gets an error, and not every driver goes on: by the source of Linux 7.3.9 and the base's settings, Wi-Fi cards with the driver `ath10k` would not start (`ath10k_debug_register()` gives the
     error on, and `ath10k_core_register()` stops). With the guard no driver notices anything.
  2. Naming the way and leaving it open: it costs four instructions to close.
  3. `lockdown=confidentiality`, which closes debugfs whole: it takes `bpf_probe_read_kernel` from Easy Anti-Cheat's programs ([protected-gaming-mode.md](protected-gaming-mode.md#11-why-integrity-not-confidentiality)).
  4. In General Mode as well: people look for faults there.
- **Consequences:** tools that read debugfs, such as `umr` for AMD's cards, need General Mode. That was so since 0.1.9 for everybody who did not mount it by hand. tracefs is another folder and stays.
- **Evidence:** E-673, [record](../evidence/fixes/memory-guard/README.md).

### D-325

**The dashboard opens in a simple view, and a switch shows the technical one (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-630). UNIT; the pages were drawn with real GTK 4.14 in a container. Not seen on a KDE desktop.
- **Context:** the dashboard's first page says "Local verification on this machine: the measured boot log is checked against this machine's TPM PCRs". That is exact, and a player who wants to know whether a game
  will start cannot use it. [D-258](#d-258) gave plain words to four checks that do not count. The checks that do count, and what to do about them, stayed technical.
- **Decision:**
  1. The window opens in the **simple view** for everybody, also after an update from a version without it. It has the pages Overview, Games, Updates and Problems. Overview says whether this PC meets the security
     requirements, what is wrong, what to do, what was checked in five lines, and what is good to know.
  2. The switch **Advanced** in the header bar (Alt and A) shows all six pages as they were before. The choice is kept as an empty file in the person's own settings, `~/.config/tgos/dashboard-advanced`. A page that only the
     Advanced view has (`--page checks`, `--page attestation`) opens it for that window alone.
  3. **The simple view hides terms, never a problem.** The words come from the same model as the Advanced view, after the verdict was made. The page is never milder than the verdict, and it is green only when the verdict is met,
     fresh, from this PC and not from a virtual machine. Every failed or unclear check that counts has a line. Three kinds share one line instead: checks that only wait for another failed one, for example because the
     record of the start is not proven (the page counts them, and the Advanced view names them); checks without any result; and what General mode itself switches off, as long as a restart is all that it needs. An added start option or a driver without a signature is named in General mode too, because the restart does not repair it.
  4. **No advice is cut.** The engine's advice is translated sentence by sentence, and a sentence that is not known word for word stands there as it is, under "What to do, in technical words". [sentences.md](../evidence/simple-dashboard/sentences.md) holds
     every pair of sentences, and a test compares it with the code, so a change on either side has to be read again. Commands stay complete. The advice about Windows' BitLocker recovery key stands before the steps, wherever they lead into the BIOS
     settings or change the firmware: nobody can read the page there.
  5. A check, a warning or a message that the simple view does not know is shown in its own technical words. It is not left out. Notes that are only information stand in the Advanced view alone. The page Problems quotes the engine too, so its advice is translated in the same way.
  6. The short names of the checks (SB-1) stay beside the lines, small, because the help pages and the reports use them.
- **What does not change:** which checks there are and what each one answers, the verdict, the exit codes, what a verifier counts, and which files the window accepts ([INV-18](security-invariants.md#inv-18)). `--screenshot` draws the Advanced view
  unless `--view simple` is given, so the pictures of releases stay comparable.
- **What changes outside the simple view:** two advices in `tgos status`: for SB-3, when the list of added keys could not be read, "delete no key" in place of "remove keys", and for K-2, an unsigned driver is named also when there is no record of the
  start. `tgos why` and its notice count more exactly which checks failed on their own and which only wait for another one. `--dump-model` has two more keys, `.games.untrusted` and `.notices[].kind`.
- **Rejected:** a second program for beginners (two programs can disagree). Asking at the first start which view a person wants (somebody who does not know the terms cannot answer that). Keeping the Advanced view for people who used the
  dashboard before (one click brings it back, and stays). Hiding the notes that do not count (SB-5 is a real gap). A click on each line for its details (the page would be the Advanced view again).
- **Evidence:** E-630, [record](../evidence/simple-dashboard/README.md), `tests/test_dashboard_simple.py`, `tests/test_dashboard_window.py`.
- **Continued by** [D-326](#d-326): shorter, and in the language that people talk.

### D-326

**What a player reads is short and casual: "It's on", not "It is on" (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-631). UNIT.
- **Context:** the first pictures of the simple view ([D-325](#d-325)) had a paragraph of four sentences under the headline: how many checks count, who published them, that three more are TGOS's own, whose result this is, and which page
  says more. A player needs none of that to know how it stands. And sentences such as "It is on." are correct, but nobody talks like that.
- **Decision:**
  1. The top of the page says how it stands and what that means for games, in at most four short sentences and 260 characters. When all is well: "It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher."
     Where the checks come from, and that the result is TGOS's own, is in the Advanced view and in "About".
  2. What holds for every line of a list is said once, in its heading. Under "Good to know" that is: nothing here changes the result, and a note with something to do says so. Checks that do not count, gave no answer and leave nothing to do
     are counted in one line ("3 more checks gave no answer") when there are two or more; the Advanced view names them. A failed check, a warning, and an unclear one with something to do keep a line of their own.
  3. Everything that the program itself says to a player uses the short forms ("it's", "isn't", "can't") and everyday words: the four pages of the simple view, the questions and the notices, `tgos why` and `tgos games`, the reports about crashes,
     and the messages about a failing disk, a copied disk and a keyboard at the locked PC. A test reads the texts in the code and names each long form.
  4. A technical name is left out where a plain one says the same. The notice at the login names "Secure Boot and the memory protection IOMMU", not "SB-1 (UEFI Secure Boot enabled), IO-1 (IOMMU enabled and strict (DMA protection))".
- **What does not change:** what is said about this PC. No problem, no command, no warning and no "likely, not proven" went away, and the page is as strict as before (the tests of D-325). One sentence is no longer said where it was wrong: that games may refuse to start, when all that fails is a demand of TGOS's own. Words of the policy engine and of other programs stay as they
  are where they are searched for or quoted. `tgos status` and the Advanced view keep their exact language. The documents do too.
- **Rejected:** a program that shortens every text when it is drawn (it would also change quoted words). Short forms in the policy engine's own texts (other programs, the lab and the evidence compare them).
- **Evidence:** E-631, [record](../evidence/simple-dashboard/README.md), `tests/test_dashboard_simple.py`.

### D-335

**TGOS's initrd counts the changed local settings and measures the numbers; K-14 shows them (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-650, UNIT; what a real installation changes by itself: E-651, VIRTUAL; whole starts: E-652, VIRTUAL). K-14 is shown and not counted. Like K-11 and K-13 it
  proves nothing for a release until that release's initrd is marked `pins_deployment` ([D-121](#d-121)), and that waits for [KI-314](known-issues.md).
- **Context:** the proof of a start covers the firmware, the boot loader, the kernel, the initrd and the command line, and K-11 is to cover the files below `/usr`. It said nothing about `/etc` and `/var`
  (threat model, [R10](threat-model.md#r10--the-deployment-is-not-pinned-and-userspace-and-etc-are-not-measured--open)). There an administrator can add a service that starts right after the initrd, switch one of TGOS's own off,
  or name a library that every program loads, and the evidence of that start was the same as before ([KI-375](known-issues.md)).
- **Decision:**
  1. On a protected start `tgos-measure-deployment` runs `tgos-read-settings` after the posture word and before the deployment's word, so before anything of the system runs and before the initrd mounts what the system's
     `/etc/fstab` asks for. It compares `/etc` with `/usr/etc`, the copy that the version came with and that the deployment's digest covers: kind of file, mode, owner, a link's target, and the bytes (SHA-256 of both). It
     also reads the places in `/var` from which systemd or root's programs take units, programs, libraries or extensions (`/usr/local`, `/var/lib/extensions`, root's and the login screen's own units, and others: `places()` in the script).
     Three files are every PC's own and are read line by line: `/etc/passwd` and `/etc/group` for root's number, the version's own accounts and its groups, and `/etc/fstab` for a drive in an unusual place, a type whose mounting starts a program, and
     an option of systemd's that starts a unit. A link in the place of a file that is left out counts, and so does a link on the way to the folder of a drive: systemd follows both.
  2. It measures **one word of twelve numbers**: `tgos-settings:v1;services=<n>;dropins=<n>;switches=<n>;loader=<n>;kernel=<n>;devices=<n>;rights=<n>;scripts=<n>;programs=<n>;extensions=<n>;mounts=<n>;other=<n>`. Each is 0 to 9,
     `many`, or `?` where something of that kind could not be read. What fits no kind counts as `other`, so a place that nobody thought of is still seen. When the comparison fails or takes more than 60 seconds the word is
     `tgos-settings:unreadable`; it never stops a start.
  3. **No name, no content and no digest of a setting leaves the PC.** The names stay in `/run/tgos-settings/changed`, which only root can read, until the PC is switched off. `sudo tgos status` and the dashboard show them there when they fit the measured numbers.
  4. **An untouched PC shows twelve zeros.** What every PC writes into `/etc` by itself is left out: by name where the file can start or load nothing (host name, networks, printers, `/etc/bazzite`), and by name and content where the place
     could hold more (the language and the keyboard, which root's shells read as shell code, TuneD's files, the start target that the installer sets, the shares of memory and processor time that `uresourced` writes for each account, the group of `/etc/cups`). The list comes from a PC straight from the installer (E-651) and one after a login at the screen (E-652). Two files that
     systemd writes again at each version's first start, `/etc/udev/hwdb.bin` and `/etc/ld.so.cache`, are now written in the image build in the same way, so that they do not differ.
     An update does the same to SELinux's policy: ostree builds it again in each new version (`semodule -N --refresh`), with the same rules in another order. The image build therefore runs that command too, and a changed policy still counts; only ostree's counter
     (`commit_num`) is left out. `/etc/crypto-policies/config` is left out while it says `DEFAULT` and nothing else, because the base of 0.1.9 wrote it like that at each start (E-652).
  5. K-14 is `pass` for zero, `warn` for any change, `unknown` where the word proves nothing (K-11's conditions), where a kind was not read, or where no list names the version. It is never `fail`, and it does not count.
  6. A layer over `/usr` is a start that is not pinned: `tgos-deployment:unpinned:usr-covered` ([KI-376](known-issues.md)). ostree mounts one when `ostree admin unlock --hotfix` was used; the initrd still measured the version's digest then.
- **Why a warning and not a failure:** the numbers do not say who changed something or whether it is bad. A launcher's service, a driver tool, a printer's driver and Epic's own anti-cheat (a system extension) are changes too. A judge that wants an
  unchanged system can ask for it: `tgos verify-result --require-pass K-14`.
- **What it costs:** each protected start of the lab's VMs was 1.8 to 2.2 seconds longer, most of it for reading the files of `/etc` and of its copy (about 5,800, 80 MB). Two readers run at once; eight gained 0.15 seconds more in a trial. On a real PC it has not been
  measured.
- **What a judge of an older version makes of the word:** for 0.1.9 and 0.1.10 the new version's initrd is in no list, so K-10 fails and the result is `not_met`, as for every version newer than the judge. With newer lists and the old code, K-10 passes, K-11
  says "no TGOS deployment measurement follows the posture word" and K-13 is `unknown`; both do not count, and the six checks that take the posture word's states ([D-219](#d-219)) fall back to what they were without it. So lists and code belong together, as each
  release brings them. Tried with the code of 0.1.9 and of `dev` before this change (UNIT).
- **Rejected alternatives and why:**
  1. A digest of `/etc` in the word. It would be different on every PC and the same at each start, so it would name the PC to every judge ([INV-19](security-invariants.md#inv-19)), and a short setting could be guessed from it.
  2. A digest with a random number that stays on the PC. It proves nothing by itself: a player would first have to hand over the settings and the number. It can be added as a second version of the word when a judge has a use for it.
  3. The list of changed names to the judge. A file name in `/etc` can hold a person's name, an employer's VPN or a program's name.
  4. The content of each added unit and of the program that it starts. A unit can start anything anywhere, so the list would never be complete, and the word would sound as if it were.
  5. A comparison in a service of the running system. Root can change that service, and extend PCR 11 with whatever it should have said.
  6. Count K-14 in the verdict. Then a printer's driver would keep a player out of a game.
- **What stays open, also with this:**
  - The system's own files below `/usr` are proven only when K-11 is, and the repair that K-11 waits for has not been reviewed ([KI-314](known-issues.md)). Until then nobody should read K-14 as proof: somebody with root's rights could prepare a start whose word is right
    while other files run.
  - A number says that something changed, not what it does. The program behind an added service can change while the number stays the same. A setting that was changed once also stays different after updates.
  - A drive whose folder lies in a person's own folder (`/home/<name>/...`) is mounted where a link there leads. The initrd sees such a link only when `/var/home` is no file system of its own, and the installer makes a btrfs subvolume for it.
  - What a person's own account starts after the login is not covered, and neither is what root does after the start: the next protected start shows only what was left in the settings.
  - An account that was added counts only when it takes the number of root or of one of the version's accounts. Which people may use root's rights, and any password, is not counted: every PC has its own. Of the login screen's
    account only the places are read from which it takes units, variables and programs. Programs from Flathub and Homebrew are a player's own and are not looked at.
  - The first start after an update from 0.1.10 or older counts the two files of point 4 that systemd writes once (`loader=1`, `devices=1`), because the old version's own copies are still there. The next start shows zero again (E-652).
- **Evidence:** E-650, E-651, E-652, [record](../evidence/settings-in-the-start-proof/README.md), `tests/test_settings.py`, `tests/test_pin_initrd_scripts.py`.

### D-350

**One PC, one player: a proof can be tied to a player's connection (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-680 to E-682). UNIT, and VIRTUAL with two VMs. It is an offer to makers of games and anti-cheats; none uses it.
- **Context:** a signed result says that a PC with this TPM started in a protected way. A game server could give a challenge, but any PC can answer one: with two simulated PCs the clean one answered for the other, and `tgos verify-result --challenge` accepted it (E-680).
  The attack is known since 2008, and every proof by a TPM has it. [R6](threat-model.md#r6--relay--cuckoo-attestation--partial--out-of-scope-fixable) left the answer to the vendors.
- **Decision:** TGOS has both sides of an answer now, small enough to be read, and a page that says what a maker has to do and what stays possible ([one-pc-one-player.md](one-pc-one-player.md)).
  1. Both ends of the player's own TLS 1.3 connection take a secret value from it (the exporter of RFC 9846 §7.5) with a new nonce for each question. A hash over the nonce, this value, the account and the number of the question is the *binding*
     (formula and test vector in the page). It is never sent as a value of the connection, and the verifier learns neither account nor connection.
  2. The binding has a field of its own in the request and in the signed result (`session_binding`), and the TPM signs it under a label of its own (`tgos-attest-session-v1`). A request with a challenge and a binding is refused.
  3. The PC's part is `tgos session`: questions in, signed answers out, one line of JSON each. It opens no socket and no service. It gives a silent verifier up after 20 seconds, a third of the time that a game server allows for an answer, and it keeps the keys while the verifier is away:
     else each PC would make them anew every few seconds during an outage, while somebody plays on it.
  4. The judge's part is `tgos.session.PlayerSessions`: signature, binding, the maker's rules, the same TPM and the same start as before, in this order; a new question every few minutes, at a time that differs from player to player; the end of the game when no
     answer comes, also when the server's own loop has died. A game server that has no key of a verifier, or rules that could never be met, does not start; rules that fail with an error let nobody play. `strict_rules` is where to start (`met` on a physical TPM and TGOS
     baseline 1); it is no default, and a maker can ask for more.
  5. One TPM carries one account at a time, and the newest wins. Several connections of one account are fine, so a player who reconnects is not locked out.
  6. The maker's rules, and with them a list of banned TPMs, see a result only after its signature and its binding have matched. So nobody can hand in another player's proof and get that player banned.
- **Rejected alternatives and why:**
  1. *The binding as a kind of challenge, with a prefix, and no change of the verifier.* This was our first design. A review showed that every released version signs any challenge it is given, also one with that prefix: somebody who gets a clean PC to answer a challenge would have had a proof for a
     connection which that PC never had. With a label of its own the TPM's signature says what was asked for.
  2. *The fixed value `tls-exporter` of [RFC 9266](https://www.rfc-editor.org/rfc/rfc9266.html).* It is the same for the whole connection, and that RFC allows one authentication with it per connection. We ask again during play.
  3. *A key in the TPM for the connection (`TPM2_Certify`, or a client certificate whose key the TPM holds).* It shows that this TPM takes part in the connection, which the binding shows too. The PC's administrator can use such a key for any connection, so it stops nobody more.
  4. *A short renewal during play: a quote alone, without logs.* A second way into the verifier with rules of its own. A whole proof took 0.7 to 1.1 seconds with a TPM in software (UNIT; not measured on a physical one, which is slower), and the keys stay prepared. To be looked at again if a measurement on real TPMs shows that it disturbs a game.
  5. *A time limit as a test of distance.* A PC in the same network adds 1.5 ms, and TPMs differ among each other by some 600 ms (sources in the page).
  6. *One TPM, one connection.* Locks out a player whose old connection has not ended yet.
  7. *A local service that any program may ask for a proof.* A harmful program could then lend an honest player's PC to somebody else, without administrator rights.
  8. *A list of the programs that ran, from IMA.* Passing a line of text on takes no special program, so the list would show nothing.
- **Not built, and could narrow it:** only one measured program may ask the TPM for a proof, and SELinux keeps the administrator from giving it an exported value by hand. That holds only when there is no permissive or unconfined way to it, when the judge reads the policy's hash and the enforcing state
  from the TPM-bound part of IMA's list, and when the judge knows the programs of the running version (K-11). Then a helper would need a flaw or a changed system, which the proof shows. It would not stop a second PC that steers the game.
- **Consequences:** a game server that follows the page refuses a saved proof and a proof that a clean PC made for a connection of its own. It lets one TPM carry one account at a time: a second one takes the first one's place. It ends the game at the next question when the clean PC is gone or was restarted. With the
  numbers it starts with, an answer is good for up to 420 seconds, so a helper who leaves after the login can carry a match under seven minutes; a server for short matches asks before each. **A clean PC whose administrator, or a program with such rights,
  answers for one other player during the whole match still passes** (KI-390); so does a game that runs on the clean PC and is steered from another. A cheater then needs one more genuine PC, or TPM, for each account that plays at the same time, and it can be banned. Whether a proof during play makes a game stutter was not measured.
  A verifier older than this ignores the field and refuses the quote, so nothing passes by mistake.
- **Evidence:** E-680 to E-682, [record](../evidence/player-session/README.md), `tests/test_player_session.py`, `lab/edge-cases.py` (`a-clean-pc-answers-for-another`). Two readings of the design, one for how a game's operator would use it and one for claims that go too far, changed points 2 and 6, the spread questions, more time while the verifier is down, and the page's
  sections on several verifiers, bans and load balancers. A third, of the protocol alone, was planned and not done. Three reviews of the finished change found more, and E-682 has what they found and what was repaired. [attestation-protocol.md §7c](attestation-protocol.md#7c-tied-to-a-players-connection).

### D-355

**A PC counts as a virtual machine by its own signs too, and a real chip in one does not give `met` (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-690 to E-692). The checks VIRTUAL, the verdict UNIT ([record](../evidence/virtual-signs/README.md)). No real chip was handed to a virtual machine **[UNTESTED]**.
- **Context:** TPM-1 and VIRT-1 asked only `systemd-detect-virt`, or the processor's flag when that failed. When it said "none", the PC's own check passed TPM-1 and could say `met` in a virtual machine ([KI-42](known-issues.md)). In the verifier the
  certificate of a virtual TPM settles this. It does not for a real chip that a virtual machine uses: there `met` was possible even when the machine itself said `kvm`.
- **Decision:**
  1. Six kinds of signs count beside systemd's word: the firmware's name in the start-up log, the processor's hypervisor flag, the makers of the ACPI tables, ACPI devices and PCI devices that only virtual machines have, and a TPM that says it is a program
     ([`virtual.py`](../src/tgos/policy/virtual.py)).
  2. One sign is enough, and it **only takes away**: TPM-1 and VIRT-1 warn, so the verdict is at most `met_on_virtual_tpm`. No sign is never "this is a real PC"; in a remote result VIRT-1 then stays `unknown`.
  3. This holds in the verifier too, also for a real chip. The signs that the PC reports are its own word, and a word may only take away ([D-023](#d-023)). A firmware's name in the start-up log cannot accuse a PC falsely: PCR 0, which the chip signs, holds its digest.
     VIRT-1 then has the basis `measured`, unless the PC also reports signs itself. The other way round it proves nothing: the chip signs neither the text nor the type of an event, so a PC that changes the log it sends can leave the name out.
  4. A sign has to have a source, and what real PCs show too is left out. The list was held against the ACPI tables of 721 real PCs, the PCI devices of 275,146 and 14 real start-up logs without a false alarm (E-692). The processor's flag and the TPM's maker could not be held against data.
     systemd's own word is wrong on a few old PCs (`vm-other` on 3 of about 162,800, none with firmware after 2014). It counts all the same, as it did on the PC before.
  5. A container is no virtual machine: its TPM is the PC's own. When systemd names one, VIRT-1 says so, and TPM-1 in the verifier passes as before.
  6. What the attester sends is shown only in the exact form that such a sign has. Anything else counts and is not repeated.
- **What does not change:** which checks count, the exit codes and the state names. `met_on_virtual_tpm` is also the state for a real chip in a virtual machine: a fourth state would be new to everyone who reads results, and what it says to do is the same. VIRT-1 and `hardware_trust` show which of the two it
  is. TGOS baseline 1 keeps its definition: a machine that says it is virtual, by systemd's word or by a sign that it read, does not meet it. An older agent sends no list of signs; then the log, systemd's word and the processor's flag, which it sends, decide.
- **Rejected alternatives and why:**
  1. *The TPM's certificate in the local check.* The chip's certificate and the proof that the chip holds it need a second party that asks. A check on the PC alone can be given another chip's certificate.
  2. *Measuring how long instructions take.* Times differ between processors and power states. That gives false alarms, and nothing that somebody else can check.
  3. *Broader rules for the log:* firmware parts below 16 MiB, no version, an empty owner's key, a log that does not fit the chip. Real PCs have each of them (E-692).
  4. *The table `WAET`, Microsoft's or Google's names, virtio's vendor id, the chipset that QEMU imitates.* The first adds nothing to the makers' names, and real PCs have the others.
  5. *Virtual machine programs installed on the PC.* They say nothing about the PC they are installed on.
  6. *A new signed fact about the kind of TPM.* The signed result names the maker already (`platform.tpm_manufacturer`), so a service that wants only TPMs inside the processor can ask for that.
  7. *A list of the PCR 0 values of known firmware for virtual machines*, so that a changed log does not help. It would need an entry for each version of each distribution's package, and firmware with another name has another value.
- **Limits:** a real chip that nothing else started still gives `met` in a virtual machine that shows none of the signs, or that leaves them out of the report it sends ([KI-395](known-issues.md)). In a remote result the signs find only a machine that reports honestly.
  The signs are read by `tgos status` and `tgos attest`. The project's own tools for records (`tools/first-start-report.py`, `bench/`, `lab/suite/physical.py`) still take a PC for real by systemd's word alone; whoever runs them knows which PC it is. Baseline 1's published note says that TPM-1 may warn only for a virtual TPM.
  A baseline is not changed once it is released, so the note does not name the new case. A layer below the kernel that TGOS itself would add one day (E-570) sets the processor's flag, and this rule would have to know it by then.
- **Evidence:** E-690 to E-692, [record](../evidence/virtual-signs/README.md), `tests/test_virtual_signs.py`.

### D-356

**No virtual machine is disguised in the lab (2026-12-23)**

- **Status:** accepted (E-691).
- **Context:** whether `tgos status` notices a virtual machine that systemd does not report had never been tried, because the lab must not hide a virtual machine ([`lab/lib.sh`](../lab/lib.sh), rule 1 of [CONTRIBUTING.md](../CONTRIBUTING.md#rules-that-are-never-broken)).
- **Decision:** the rule stays, without an exception. The check depends on systemd's answer and not on how it came about, so the test gives `tgos status` a stand-in for `systemd-detect-virt` that says "none", in an ordinary virtual machine. A TPM that another start has already used is a
  software TPM that stays switched on between two machines ([`two-starts.py`](../evidence/virtual-signs/two-starts.py)).
- **Rejected:** an exception for one test. It would show the same thing, and it would put instructions for hiding a virtual machine into a public repository.
- **Not shown by it:** how a machine looks that somebody has disguised well. [KI-395](known-issues.md) takes it that such a machine shows no sign at all.

### D-360

**No key for tested versions stays on GitHub or on a PC: they are signed by hand from a USB stick, and the developer builds have a key of their own (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10. The code is ready and shown with test keys (UNIT; VIRTUAL, E-702). **The real keys are unchanged:** making the new ones and taking the old one away are steps by hand ([guide](update-keys.md)). Until they are done, every
  version is signed as before. It changes [D-012](#d-012) (one common key, signed on GitHub) and uses the change of keys of [D-177](#d-177).
- **Context:** both private keys are on the development PC, and the main one is a secret of the GitHub repository ([KI-13, KI-14](known-issues.md#security-residual-risks)). Whoever can push can add a workflow that reads every secret of the repository. A push token was on a PC in everyday use, where every
  program of that account can read it. So one stolen token was enough for both things a thief needs: the key, and the right to publish under the address that every PC follows. The same key also signed each untested developer build.
- **Decision:**
  1. **A key for developer builds only.** PCs accept it for `tgos-dev` and `tgos-nvidia-dev` and nowhere else. It is the only key that GitHub is meant to hold.
  2. **Tested versions are signed off GitHub**, with `tools/update-keys.py sign` from a USB stick. The result, `release/signatures/VERSION.json`, is public. GitHub's job checks it against the tested digests and the keys of every published version, and puts it next to the images.
     A stolen GitHub login can still upload an image, but no PC accepts it as a tested version.
  3. **A new main key and a new spare** replace the first two in the same version, because those must count as possibly copied. The first main key signs along, so PCs with 0.1.6 to 0.1.10 keep getting updates.
  4. **Two sticks with two passphrases on paper.** The working stick has the main keys. The safe stick has all of them and lies somewhere else. The program makes the passphrases (20 characters, 100 bits), so that a found stick is worth nothing.
     With one stick, the safe copy is a file ([D-361](#d-361)).
  5. **What is signed comes from the PC that ran the release run.** The person types both digests, whole; the program compares them with the list on GitHub, reads the images, and refuses to sign when they would make PCs trust any other key. (Twelve
     characters were enough at first. A review showed that another image with the same twelve is found in hours.) After a release run on GitHub's machines there is no second source, and the guide says so.
  6. **Nothing is removed before both sticks were read back and opened.** `finish` deletes GitHub's old key only after that, only when `stable` is 0.1.10 or later and the newest developer builds have the new keys, and only after a typed word. It does not wait for the version
     with the new keys: until then the stick can sign a repair of 0.1.10, and the main key leaves GitHub weeks earlier. The price: in that time a PC with 0.1.10 cannot go to the developer builds.
- **Rejected alternatives and why:**
  1. *A GitHub environment with a required reviewer for the present secret.* It stops a mistake, not a thief: a token with the scope `repo` can approve a waiting deployment and change the environment's rules (GitHub's documentation, read on 2026-12-23). The
     project has one account, so the reviewer and the thief would be the same login.
  2. *Two signatures, one from GitHub and one from the stick.* The containers policy can ask for both. But PCs up to 0.1.10 ask for one, the second adds little once the first is offline, and losing either would stop all updates.
  3. *Signing without a stored key (Sigstore's Fulcio), bound to the workflow.* The identity is then the GitHub account and its workflow, so a stolen account signs. PCs up to 0.1.10 could not check it either.
  4. *A hardware token (YubiKey, or the PC's TPM).* It would be better against a program that reads the key while it is in use. `skopeo` does not sign with one, it costs money, and a key that cannot be copied needs a second device for the spare. The TPM is
     shared with Windows and stays untouched ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 5). Worth a new look later.
  5. *Signing on a system without a network.* The program could not compare the images with the registry then, and a step that is awkward gets skipped. Possible with the same stick.
  6. *Moving only the spare.* It closes nothing: the main key stays readable.
- **Consequences:**
  - A release has a step by hand: the maintainer plugs in the stick, about five minutes. Without it nothing is published. GitHub's job waits for it by failing with a message that says so.
  - Losing both sticks ends the updates of every PC for good. The guide names a printed page as the third copy, and a check once a year.
  - New public keys go into the source only on a commit whose version number is not published yet. From then until that version is `stable`, a PC on developer builds cannot return to the tested versions with `ujust tgos-updates`, only by the boot menu.
  - PCs with 0.1.6 to 0.1.10 are protected only when they run a later version. A PC that goes back to one of these trusts the first keys again (as D-177 says).
  - The program knows only this first change. The next one needs an addition ([KI-400](known-issues.md)).
  - What it does not solve is listed in the [guide](update-keys.md#what-this-does-not-solve).
- **Evidence:** E-700 (the plan, the program and the base's own `skopeo` and `bootc`), E-701 (GitHub's scripts), E-702 (a whole TGOS in a VM); [record](../evidence/update-keys/README.md); `tests/test_update_keys.py`, `tests/test_update_source.py`.

### D-361

**With one USB stick, the safe copy of the keys for updates is a closed file in a cloud drive (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10. UNIT with test keys (E-703); not done with the real keys **[UNTESTED]**. It adds a second way to point 4 of [D-360](#d-360), whose first way stays the better one.
- **Context:** [D-360](#d-360) asks for two USB sticks. When only one is at hand, the new keys would not be made before the next version is frozen, and that version would ship the old keys, which one stolen GitHub login can read. The gap would stay for every PC.
- **Decision:**
  1. `make --one-stick` writes the working copy on the stick, and the safe copy into one file, `TGOS-safe-copy-XXXXXX.zip` with the start of its SHA-256 in the name, for a cloud drive. The keys in it are closed one by one with the passphrase "safe" (100 bits, only on paper). The place learns what the file is for, its date and the public
     keys, and it holds the closed keys; without the passphrase it cannot open them.
  2. The program deletes the PC's own copy and wants the file back. It takes only a file that came to this PC after that and is the same, byte for byte, then opens it and tries every key. This is weaker than taking a stick out: the program cannot see where the file was.
  3. The working stick keeps the file's SHA-256. So `check` and `finish` see every change, also in the pages that are no keys. Both want the file downloaded once more, because a download of last month does not show that the cloud drive still has it. The stick notes the day on
     which the file was last good. `sign` shows it at each release and asks for a check after 60 days, because a file can vanish from a cloud drive without a sign.
  4. The file has no program in it, and nothing in it is run or unpacked by hand: whoever gets into its place could change it. A new stick is made from it with `copy`, which writes the keys anew and reads the stick back. A new working stick gets the main keys only, and a new passphrase, so that the
     spare does not go to every release and a lost stick stays closed. `copy` also doubles a working stick, for the day on which the safe copy is gone. No text of the program calls a stick worthless because the project has other keys:
     a stolen GitHub login can cause that. Without the old stick the file can only be compared with the
     project's public keys. A changed key can then make the program refuse it, or hang; it cannot pass for a good one, and not take more than 1 GB of memory. A stick that was made
     without the old one says that it does not know the file (an empty `safe_file` in its `keys.json`), and does not note what it could not compare.
  5. The passphrase "safe" goes on two papers, both tried at once, for two houses: after a fire the file is all that is left, and worth nothing without it.
- **What it gives up:** the safe copy is not offline. A stolen login of the cloud drive gives a copy that nobody notices, and then the passphrase is all that protects it, for good. The copy also depends on an account and on the way into it; a second cloud drive makes that less likely to matter. Two sticks from the start have neither weakness. A second
  stick that is made from the file later ends the dependence on the account, but not the first one.
- **Rejected alternatives and why:**
  1. *Both copies on one stick.* One lost or broken stick would end the updates of every PC for good.
  2. *The second copy on the development PC, or only on a phone.* They are in one house with the stick, and often in one place. On the PC, every program of that account could also copy the file and wait for the passphrase.
  3. *The second copy on GitHub.* The login that D-360 protects against could read and delete it, and the repository is public.
  4. *Only the printed page.* It is offline, but four keys have to be typed again without a mistake, and nobody has tried it. It stays the last resort.
  5. *Waiting for a second stick.* Better for the safe copy, worse for every PC if the freeze comes first. A version that shipped the old keys cannot be changed.
- **Evidence:** E-703; [record](../evidence/update-keys/README.md#with-one-usb-stick-e-703); `tests/test_update_keys.py`.

### D-370

**An attack counts only when it was refused for its own reason, on the build under test (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-721, E-722). UNIT; the suite also VIRTUAL, on a build of `dev` ([record](../evidence/fixes/security-suite/README.md)).
- **Context:** the suite counted any refusal: HTTP 400 for whatever reason, `not_met` with the right check, a command that failed. A verifier that was restarted, a lost connection or a claim that never arrived looked like a protection that held. The release judge
  counted 35 results without their names, and knew a build by its version number, of which 0.1.9 and 0.1.10 had four builds each ([KI-410](known-issues.md)).
- **Decision:**
  1. Each attack names the words of the reason with which it has to be refused, how many submissions it makes and how often the TPM must refuse. The judge of the tests on a real PC did this already; both use it now (`judge_tamper` in
     `tests/system/securitysuite/cases.py`). P-04 wants the verifier's words about the time limit (D-366): a verifier that was started again knows no session, and refuses each in other words.
  2. An attack that was not made, or that something else stopped, is an ERROR ("not tested: ..."), not a FAIL: it says nothing about the protection. A release needs a suite without errors, so it stops there too. The cases that only ask for a
     verdict (N-01 to N-05, N-07 and N-12) are a FAIL when none comes, as before.
  3. N-08b passes only when the general boot allows the four actions that only Protected Gaming Mode refuses: writing `/dev/mem`, writing an MSR, `iopl(3)` and `kexec_file_load`. Attaching to another program is not among them, because
     [D-244](#d-244) refuses it in every mode.
  4. A passed case that left a part of its attack out stays allowed in a run by hand and is refused in a release.
  5. After the update and on the NVIDIA image, the judge compares the name and the digest of the image that started with step 1's `release.txt`. A run counts when it began after the build, and a stage after `update` only on the VM whose `update` ran last,
     because the snapshot's name holds the version alone.
- **Rejected alternatives and why:**
  1. Repeat a case that is an ERROR. A fault that comes now and then would go unseen, and the stage can be run again by hand (`--start-at 2 --stages suite`).
  2. Digests in the lines of `summary.txt`. The rule about the VM closes the same gap without a new format, and older records can still be judged.
  3. Compare the digest in the stages `fallback` and `leave` too. In `fallback` the new version never stays up, and `leave` starts from the snapshot of `update`, whose image was compared.
- **Consequences:** when the verifier or the policy words one of these reasons anew, the suite's words have to follow, or the next release run stops with "refused for another reason". `tests/test_suite_attacks.py` finds that before a release run for ten
  of the attacks, P-03 and P-04: it makes them against the real verifier. A broken connection in the suite stops a release that would have passed before.
- **Evidence:** E-721, E-722, `tests/test_suite_refusals.py`, `tests/test_suite_attacks.py`, `tests/test_release_judge.py`, `tests/test_release_of_one_build.py`.

### D-376

**Going back, and making the running version the next start, do what the person approved (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-729, E-737, [KI-416](known-issues.md)). UNIT, with a stand-in for ostree and rpm-ostree; with the real ones in a VM: VIRTUAL, E-736. **[UNTESTED]** on a PC. It adds to [D-085](#d-085), [D-155](#d-155) and [D-158](#d-158).
- **Context:** between the question and `ostree admin set-default` lies the password, and more. The boot menu can change in that time, and the program looked at too little of it. Of two entries of one commit (one with a kernel parameter more, and one that was pinned)
  it took the first, not the one that runs, and said "Done". A package that was loaded after the question was dropped without a word. The count of the next starts ([D-176](#d-176)) stood between the last look and the call. `ujust tgos-updates` and `hold` used a place in the list from before the password.
- **Decision:**
  1. `back-now` moves the entry of its own plan, and judges the result by commit and serial, which is ostree's name for an entry.
  2. `back-now DIGEST ENTRY [ENTRY]`: the second word is the entry that the question said would start, and the last one the loaded copy that it said would go, both by ostree's name `CHECKSUM.SERIAL`. *(First by the commit alone. Then an old yes was accepted when two entries of one commit had changed places meanwhile, and the other one started: E-737.)* If another one is loaded, or one where the question named none, nothing changes and the person is asked again.
  3. The starts are counted before the last look at the list, and again when that look stops the work.
  4. `ujust tgos-updates` and `hold` run `tgos-failed-updates put-first`, which is the step of D-158: it reads the list as root right before the call, leaves everything as it is while an update runs, while `rpm-ostree` works (a package that is added by hand) or when something is loaded, and looks once more after the call. The hint for a terminal names the same word, so no
     number is typed that can be old. The word has no polkit action of its own: the password window shows the command, as before.
  5. When another program changed the list all the same, the words say that what was loaded in that moment is gone: an update comes again with the next daily update, a package has to be added again.
  6. The question, and the login notice after greenboot went back, say that the PC is without the newer version's repairs until the next one comes.
- **What it costs:** who loads a package or gets an update between the question and the password has to run the command again. A `back-now` that somebody typed or scripted with two words refuses when a copy of the newer version is loaded, and so does one with a commit without its serial, as long as rpm-ostree names serials (it did in every status that we recorded).
- **Rejected:** (1) The word `drop` instead of the copy's name: a second package that was added meanwhile would go unnamed. (2) To read the place in the recipe with a root shell: a second copy of D-158's step, and a password window that shows a script. (3) To look whether another program holds ostree's lock: the gap between that look and the call would stay.
  (4) To put the running entry first by itself when a kernel parameter kept the PC from starting: it changes what a person set, and starts that a person cut off look the same. Its own case stays open ([KI-417](known-issues.md)).
- **Consequences:** one gap stays. `sudo bootc upgrade` typed by hand runs in no unit that is asked, and holds ostree's lock. `ostree` waits up to 120 s for the lock and then uses the place it was given. `put-first` sets the order again then; `back` changes no list, says so and can be run again. The update that was loaded is gone in both cases.
  The name of an entry is not a name for ever: ostree gives `CHECKSUM.1` again when that entry was removed and another one of the same commit is made (seen with ostree 2024.5, not the version in TGOS), and a second `stateroot` counts by itself. An administrator who does that between the question and the password gets the new entry of that name.
- **Evidence:** E-729, E-737, `tests/test_way_back_approved.py`, [record](../evidence/fixes/way-back/README.md).

### D-377

**A version that was only offered stands apart in the list of skipped versions (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-730). UNIT, with the programs of the tags v0.1.8, v0.1.9 and v0.1.10.
- **Context:** every version on a PC reads the same `/var/lib/tgos/failed-updates.json`. [D-304](#d-304) notes an older version there that an update offered. The released programs do not know the word `"by": "older"`: they skip everything under `entries` as a version that failed on this PC. A person who goes back to one of them, past
  a version that was only offered, would never get that good version, and would read that it had failed. D-304 is in no release yet, so the file can still be written in another way.
- **Decision:** offers stand under the key `offered` of the same file, and `entries` holds only versions that failed or were left on this PC. The program reads both. The name of the format stays, because the released programs read the file by it.
- **What it costs:** a released program that writes the list leaves the offers out. The next daily update notes an offer again, and the person can be told of it a second time.
- **Rejected:** (1) A new number of the format: the released programs would then skip nothing, and load a version again that failed here. (2) A file of its own: one more file to write, to read and to protect.
- **Consequences:** a later version may add keys to a file that older versions read too; what is under the old ones keeps its meaning.
- **Evidence:** E-730, `tests/test_older_update.py`, [the released programs with the new file](../evidence/fixes/way-back/README.md).

### D-373

**One check at a time writes the status, a check from before a sleep is old, and a unit of its own starts the check after a sleep (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-726). UNIT; in a VM with a sleep in the middle of a check: VIRTUAL, E-736. **[UNTESTED]** with S3 on a PC.
- **Context:** `tgos-status.service`, `tgos-attest.service` and a run by hand write `/run/tgos/status.json`, and the last to end stood there, not the last to begin. systemd keeps a program over a sleep. A start of
  `tgos-status.service` at `suspend.target` ([KI-206](known-issues.md)) is refused after ten in a minute, on a clock that stands still during the sleep, and joins a check that is running when the sleep is asked for, although that check
  saw the PC before the sleep ([KI-414](known-issues.md)).
- **Decision:**
  1. The helper measures and writes under a lock (`/run/tgos/.status.json.lock`, which only root can open). A second check waits and then measures, so what is written last was measured last.
  2. The snapshot holds the time at which the measurement began and how long the PC had slept until then. If it has slept since, the dashboard calls the check old. That holds whatever became of the check after the sleep.
  3. `tgos-status-after-sleep.service` runs after every kind of sleep. It lets the count of starts begin anew and restarts the check.
  4. Nothing is green over an old check: the verdict, the mode, the tiles, the games and both views. What `pkexec tgos status` said counts for as long as a snapshot would, or until root's own file is written again.
- **Rejected alternatives and why:**
  1. Compare the times before writing, without a lock. Two programs can both compare first and then write.
  2. A lock on the folder or on `status.json`. Every program can open those, and then hold root's check up for ever.
  3. A helper that measures again when the PC slept meanwhile. A check that is over just before the sleep takes the start for after the sleep with it too, so the unit is needed anyway, and then the loop is not.
  4. No limit on the starts of `tgos-status.service`. Any program of the person at the screen may start it (INV-18), and it runs as root.
- **Consequences:** right after a sleep the dashboard says "from before the PC slept" until the new check is written, some seconds. A machine whose host stops it does not count that as a sleep.
  By the kernel's source a suspend-to-idle does not count either where the processor's driver has no idle state for it, because the clock then goes on; the lab's VM may be such a machine (not tried). There only the check after the sleep helps.
- **Evidence:** E-726, [record](../evidence/fixes/status-over-time/README.md), `tests/test_status_over_time.py`, `tests/test_dashboard_packaging.py`, `tests/test_dashboard_model.py`, `tests/test_dashboard_window.py`.

### D-374

**The attestation with the later quote stays, and with a verifier configured only its results are saved (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-726). UNIT.
- **Context:** `latest.json` is one file, and the last answer to arrive stood in it. An attestation that a sleep or the network held up could replace the one after it. And `tgos attest --verifier B --verifier-key KB`, for a game with a
  verifier of its own, replaced the result of the PC's verifier, which the dashboard and `tgos status` then called wrongly signed ([KI-414](known-issues.md)).
- **Decision:** the agent notes the PC's uptime at the quote (`quoted_at`, an unsigned note in `latest.json` only) and saves, under a lock, unless the saved result is of the same start and a later quote. With `VERIFIER_PUBLIC_KEY` in
  `/etc/tgos/attestation.conf` a result of another key is not saved. `tgos attest` says so, and `--json` prints it as before.
- **Rejected alternatives and why:**
  1. Order by the signed `issued_at`. It says when the verifier judged, and a verifier can get the older evidence later.
  2. A file for each verifier. Nothing in TGOS would read the others: the one who asks for a result has it from `--json`.
- **Consequences:** a PC without a configured verifier keeps the last result of any verifier, as before. The run record `attest-last.json` is not shown as "the last try" once a later result is saved.
  Later means by the PC's uptime in the same start (`finished_uptime` in the record), because its clock can jump.
  An attestation from before a sleep stays current for the rest of its ten minutes. The verifier signed it for that long, and a game's server that holds it cannot see the sleep either.
- **Evidence:** E-726, [record](../evidence/fixes/status-over-time/README.md), `tests/test_status_over_time.py`.

### D-375

**A password for each change of the mode, for the mode that the question names; an attestation is tried at once or not at all (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-727). UNIT; in a VM with the base's polkit 127 and its question in a terminal: VIRTUAL, E-736. **[UNTESTED]** in Plasma's password window.
- **Context:** `org.tgos.mode.switch` was `auth_admin_keep` for the person at the screen. polkit keeps such a yes for the program that asked, for five minutes, whatever it asks for then, and does not look again at the person's session or
  groups. And `tgos-attest.service` waited for `network-online.target`, so systemd held an attestation that nobody was waiting for any more ([KI-415](known-issues.md)).
- **Decision:**
  1. `auth_admin` for everybody, and the question ends with the command line, as for `pkexec tgos` ([D-074](#d-074)). The image's build stops if an action of TGOS keeps a yes.
  2. `tgos-attest.service` does not wait for the network. Without one the attestation fails at once and says that the verifier is unreachable.
- **Rejected alternatives and why:**
  1. Two actions, one for each mode, told apart by `exec.argv1`. The words would be nicer; a kept yes would still last for five minutes, and without it one action with the command line says the same.
  2. A time limit on the waiting (`JobTimeoutSec=`). An attestation within that time would still go out after the person had given up.
- **Consequences:** a person who changes the mode twice types the password twice. Nothing in the image starts an attestation by itself; an administrator who lets one start with the PC needs `After=network-online.target` and
  `Wants=network-online.target` in a file of their own beside the unit.
- **Evidence:** E-727, [record](../evidence/fixes/status-over-time/README.md), `tests/test_polkit_check.py`, `tests/test_dashboard_packaging.py`, `tests/test_dashboard_window.py`.

### D-290

**Three keys restart a PC whose screen is dead (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-581, E-582). VIRTUAL ([record](../evidence/fixes/graphics-hangs/README.md)). Not on a PC **[UNTESTED]**.
- **Context:** when a graphics card does not come back, or KWin is stuck, the PC works on and shows nothing. The desktop keeps the power button for its question about leaving, which nobody can see. Holding the button cuts the power, which can cost what programs
  have not saved, and the disk's last writes. The base leaves none of the kernel's emergency keys that restart a PC (`kernel.sysrq = 16`), and Ctrl+Alt+Del does not reach the kernel while a desktop runs.
- **Decision:** `tgos-restart-keys.service` gives the kernel its own key combination (`sysrq.reset_seq`, made for tablets and phones, `drivers/tty/sysrq.c`): the left Ctrl, the left Alt and Delete, held for five seconds. The kernel then starts `/sbin/reboot`, so systemd closes
  everything in order. The same keys once more, also for a moment only, restart the PC at once and save nothing: that is for a shutdown that hangs.
  1. **These keys** because people know them for this purpose, and because nobody holds them for five seconds in a game. A short press stays the desktop's question about leaving. A fourth key ends the count.
  2. **Early** (`sysinit.target`), so that it also works at the login and in a start that hangs behind a dark screen.
  3. **Written once.** Once a key has been pressed, the kernel adds the keys of a second write to the first ones and then waits for six ([draft for the kernel](upstream/graphics-hangs.md)). Keys that a kernel option has set already stay.
  4. `kernel.sysrq` stays as the base has it. No other emergency key is allowed by this.
  5. **Held on, they still restart in order** (added with E-738): `system.conf.d/90-tgos-restart-keys.conf` sets systemd's `CtrlAltDelBurstAction=none`. With a dead screen nobody sees when five seconds are over. The desktop ends first, then the text console behind it reads the keyboard, and keys that are
     still down reach systemd as Ctrl+Alt+Del many times a second. By its own setting (`reboot-force`) systemd then gave up the restart in order after more than seven in two seconds: most services were not stopped in order, among them the one that finishes an update, and an update that waited for the restart was lost. Letting go after five seconds was the only way that worked.
- **Rejected alternatives and why:**
  1. The kernel's options (`sysrq.reset_seq=`) on the command line. Protected Gaming Mode judges that line, so a new word needs a place in its rules and tests, and the measured line changes for every player. *(Corrected in E-578: this said that a change costs players the
     disk's unlocking through the TPM. It does not: that key is bound to PCRs 7 and 14, which do not hold the command line, [E-547](../evidence/fixes/disk-unlock/README.md).)*
  2. `tmpfiles.d`. It writes again after `systemctl soft-reboot`, which breaks the keys (see 3).
  3. `kernel.sysrq = 176` or 244 (Alt+SysRq+S, U, B). It restarts without closing anything, needs a key that many small keyboards lack, and allows more than a restart.
  4. The power button. The board cuts the power after about four seconds, before systemd's long press of five. Taking the button from the desktop would end its question about leaving.
  5. For item 5: telling people to let go in time (nobody can count on it when the screen is dark), and masking systemd's `ctrl-alt-del.target` (then Ctrl+Alt+Del would do nothing at a text login).
- **Consequences:**
  - While a program forbids a shutdown (systemd's lock "shutdown", as during an update of firmware), systemd refuses the kernel's `/sbin/reboot`, and the kernel does not look at the answer: holding the keys does nothing. But it has noted the request, so the next press of the three keys on that keyboard, however short and
    however much later, restarts the PC at once and saves nothing. The pages for players say: not during an update of the BIOS or of a device, and restart the PC from the menu if the keys once did nothing.
  - Where the console reads the keyboard (a text login, or after the desktop's session has ended), the first moment of the three keys starts an ordinary restart. That is systemd's and the base's. The base forces the restart when the keys come more than seven times in two seconds, which held keys do;
    TGOS does not (item 5). So a restart that hangs is no longer ended by pressing Ctrl+Alt+Del many times. The way for that is the kernel's: hold the three keys for five seconds, let go, press them once more.
    The setting is in the initramfs too, where the kernel's keys are not set yet: a start that hangs there is ended with the power button only. It stays when somebody switches the three keys off; its file says how to have systemd's own back.
  - After Ctrl+Alt+PrtSc with Ctrl let go first, the kernel has counted wrongly until the next start or until the keyboard is plugged in again: the three keys do nothing any more, or, if no other key came in between, Ctrl and Alt alone are enough. That is a fault of the kernel ([draft](upstream/graphics-hangs.md)). This desktop does not use Ctrl+Alt+PrtSc.
  - A child or a cat can restart the PC with three keys and five seconds. So can a program that may make up key presses (`/dev/uinput`, which the base gives to the person at the screen for Steam's controllers). An ordinary restart is allowed to that person anyway.
    New is that such a program can also restart the PC at once while another one forbids it; systemd asks for an administrator's password for that (`reboot-ignore-inhibit`). It gains no rights and changes no file.
  - It does not help when the kernel itself stands still ([KI-300](known-issues.md)), with the right Ctrl or Alt, and with a keyboard that a program has taken for itself ([KI-339](known-issues.md)).
  - The verdict, the kernel's command line and the measured boot do not change.
- **Evidence:** E-581, E-582, E-738, [record](../evidence/fixes/graphics-hangs/README.md), `tests/test_restart_keys.py`.

### D-291

**TGOS tells the player that the graphics card stopped answering (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-580, E-582). UNIT, and VIRTUAL with the driver's lines written by hand ([record](../evidence/fixes/graphics-hangs/README.md)). No card that hangs has been seen by it **[UNTESTED]**.
- **Context:** `tgos why` did not know of such a stop. A game that lost the card was "a crash" or "TGOS does not know". KWin's own message is hidden while a game fills the screen, does not name the game, and does not come at all on NVIDIA; on Intel it comes only for a card that the driver has given up, and says "was reset" there too. Whoever had to switch the PC off was never told anything.
- **Decision:** `src/tgos/graphics.py` knows the lines with which amdgpu, i915, xe and NVIDIA's driver say that the card stopped, that it came back, or that it did not.
  1. **During the game:** `tgos-game-watch.service` listens to the kernel's log while a game from Steam or Epic's launcher runs. Ten seconds after such a line, if the game has not ended, one message appears over the game: what happened, and to close the game with Alt and F4, or to restart the PC. It leaves the screen after a minute and stays in the desktop's list of notices.
     Only the messages about the card, this one and the one at the login, may cover a game: its picture stands still then.
  2. **After the game:** the stop is the reason that `tgos why` names if it came in the last three minutes of the game (in the last minute for a longer game that ended without an error), and if the kernel did not name only a program that is no game (a browser or a video program; the desktop's own programs count, because a game's picture goes through them). It goes before
     "crash" and before "stopped from outside", because a game that stands still is ended with Steam's Stop button. What an anti-cheat wrote down goes before it, and so does a program that could not be started at all. If something else keeps the game out all the same (it does not open on Linux, or a part of its anti-cheat is missing), the message says that too, with what to do about it.
     If the kernel ended the game because the memory was full, the card is not the reason.
  3. **At the next login,** once: if the card had stopped in the last ten minutes before the PC was restarted or the desktop ended, and in the last day. Not for a stop that the driver repaired and that touched only a browser or a video, nor for an error in one program's work. The program that the driver named is left out there ([D-378](#d-378)).
  4. **The words say what is known:** the driver restarted the card or a part of it, could not restart it, or wrote no line that says how it ended. What caused it is not known, and the message says so. The program that the kernel names is "the program whose work it stopped", with the sentence that this is no proof of a
     fault in it: a restart of the whole card names whoever waited. NVIDIA's driver writes only that it ended a program's work, so TGOS says no more than that.
  5. **Only the kernel's own records** count (`_TRANSPORT=kernel`), which no program of a player can write, and only a line that begins with a driver and a card's address. As in [D-256](#d-256) no process is opened. The program's name in the kernel's line is a program's own word: it is cut, cleaned and quoted.
  6. **Reading the kernel's log needs an administrator** (group `wheel`), like the first account of a TGOS PC. For any other account the report says that the log could not be read.
- **Rejected alternatives and why:**
  1. The kernel's event `WEDGED`, with a udev rule. amdgpu sends it only for a card that was repaired, i915 and xe only for one that was given up, and NVIDIA never.
  2. A setting that shows KWin's message over games. It does not name the game, and says "was reset" for a small and for a large restart alike.
  3. A message at once. A restart of the whole card mostly took up to seven seconds in public reports, and a message that is sent to a desktop in that moment is lost.
- **Consequences:** while a game runs, one `journalctl` waits for new lines. Limits: [KI-338](known-issues.md).
- **Evidence:** E-580, E-582, E-741, [record](../evidence/fixes/graphics-hangs/README.md), `tests/test_graphics.py`, `tests/test_why_game.py`.

### D-292

**What TGOS leaves alone after a hang of the graphics card (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-580). From reading; nothing of it was tried on a card.
- **Decision:** TGOS restarts neither the PC nor the desktop by itself, ends no program, and changes no setting of the drivers, of KWin or of systemd's watchdogs. Each of these was looked at:
  1. **A restart of the PC when the driver says that the restart of the card failed.** The same line also comes when the card works again. A match, or an open document, would end for nothing.
  2. **Ending the game that hung.** The kernel's line does not prove which program was at fault, and TGOS touches no game ([D-256](#d-256)).
  3. **`amdgpu.gpu_recovery`, `lockup_timeout`, `reset_method`.** Recovery is on. A longer limit makes every real hang longer. `reset_method` is one value for all cards: the gentler MODE2 exists on some RX 6000 and 7000, and on an RX 9000 the driver would report success without doing anything. The kernel marks itself as tainted for it.
  4. **KWin's watchdog** (`WatchdogSec=` for its unit). A restart of the whole card may itself hold KWin for longer than such a limit, and KWin's end closes the game, Steam and every other X11 program, and some others (E-359). It needs a trial on a card that hangs.
  5. **`RuntimeWatchdogSec`, `hardlockup_panic`, a shorter `RebootWatchdogSec`.** They are for a PC whose kernel stands still, not for this. Without a PC that freezes nobody can say whether they help or restart a healthy one. [KI-300](known-issues.md) stays open for that reason.
  6. **Bazzite's `80-gpu-reset.rules`.** It cannot match and does no harm. A repaired one would send `kill -9` to a process number that the kernel took from a thread.
- **Reopened by:** a hang on a real card with its log; the "engine soft reset" that AMD's developers discuss since December 2026, which would spare the desktop; a watchdog in KWin that upstream switches on.

### D-378

**A name that TGOS did not write is marked as a name, and a message that nobody asked for names nobody's program (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-731). UNIT; two accounts at the same time, each with a stand-in for a game, of which one crashed, in a VM: VIRTUAL, E-736.
- **Context:** the name of a game comes from a file that every program of the player can write: Steam's `appmanifest_*.acf`, the log of Epic's launcher, the lists of the other launchers. It stood in TGOS's own sentences, in a notice with TGOS's name and icon, and was quoted only if it held a full stop, "!" or "?" before
  an ordinary space. "System Update Required" needs none of these. And an administrator's `journalctl` shows the records of every account, so TGOS told one person about the crash, and about the programs, of another ([D-257](#d-257), [D-291](#d-291)).
- **Decision:**
  1. **Such a name stands in double quotation marks that it cannot close:** in the notice, in `tgos why`, on the page Problems, in the messages about the graphics card, in `tgos games`, on the page Games and in `tools/check-windows-pc.py`. A double mark in the name, also one of another script, and two marks
     in a row become one apostrophe, because `''` looks like a double mark. In the explanations the name is cut after 80 characters. The `--json` outputs have the name without the marks in a field of its own.
  2. **One exception, in the explanations:** the title that TGOS's list has for the same Steam app number, or the beginning of it, letter for letter, in large or small letters, without ™ and ®. Steam's "Call of Duty" is "Call of Duty: Warzone" in the list. A name with anything else in it, a symbol or one more word, is quoted.
  3. **"Mine" is decided by the account,** never by the name of a unit or by a path: a crash record by its `COREDUMP_UID`, Easy Anti-Cheat's log by the owner of the file.
  4. **The message at the login does not name the program** whose work the graphics driver stopped, and the driver's quoted line has "..." in its place, in every report: the kernel's lines have no account, and somebody else may have used the PC. While a game runs, and in the report about its end, the name stays: the person who plays sits in front of the PC.
- **Rejected alternatives and why:**
  1. More characters that make a name suspicious (a colon, a dash, a semicolon, a no-break space). A warning of three words needs none of them.
  2. The list's title in place of Steam's name for every listed game. Then a start of "Call of Duty" would be called one of "Call of Duty: Warzone", which is one part of that app.
  3. "The game" in front of the name, without quotation marks. Then nobody sees where the name ends and TGOS's sentence goes on.
  4. No name of a program while a game runs either. The name tells a browser from the game, and that is most of what such a report can say.
- **Consequences:** most games without an anti-cheat are not in the list, so their names now have quotation marks in every message. Whoever uses the PC alone does not read the program's name after a login any more; the kernel's log has it (`journalctl -k`). Limits: [KI-419](known-issues.md).
- **Evidence:** E-731, [record](../evidence/fixes/diagnosis/README.md), `tests/test_diagnosis.py`, `tests/test_launchers.py`.

### D-280

**While a game runs, its memory stays out of the swap, and no program takes the last of it (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10. VIRTUAL, with stand-ins for the game and the other programs. Nobody has played a real game through a memory shortage with it yet.
- **Context:** when one program takes more and more memory, the kernel takes it back from all programs in turn. On 2026-12-22 seven eighths of a running game ended up in the swap; the game and the desktop stood still for about half a minute, until the
  kernel ended the program that was the cause (E-560, KI-325). We repeated it in a small VM and in a whole TGOS: with a program that takes 250 MiB each second the game's stand-in lost up to 22 s in the first, and with a script like that one up to 29 s in the second, in single stops of up to 2.0 and 2.2 s. With a slow leak at the end of a full swap it lost 109 s (E-561, E-562).
- **Decision:** while Steam runs a game, [`tgos-game-memory`](../image/files/usr/libexec/tgos/tgos-game-memory) looks after its memory. It is a program in the person's own session and has no extra rights. It does two things.

  **The game stays in the memory.** Nothing of it may go into the swap (`memory.swap.max` 0 for its control group), so the other programs give up memory first.
  1. *Only a game that leaves room.* The setting holds while the games need less than what remains when the kernel's and the graphics driver's memory is taken off, and a fifth of the memory (2.5 GiB at least) is kept for everything else. That is
     about 4 GiB on a PC with 8 GB, 11 on 16, 22.5 on 32. A larger game may go into the swap as before, because the kernel would have to end it otherwise. The driver's part is counted because it is large where the graphics chip shares the memory.
  2. *Only a game that is played.* A game that has used less than a fifth of one processor core for five minutes was left open, and the programs in use get the memory. A game with less than a tenth of the memory takes little from them and stays.
  3. *Not while the PC goes to sleep.* The driver of an AMD card moves the card's memory into the main memory first. A hook of `systemd-sleep` lets the games go before it; the program takes them back after waking.
  4. *The kernel's choice.* When the memory is used up, the kernel ends the program with the most memory plus a score. A person's programs have the score 200. The game's processes get 100, and so do KDE's window manager and panel, because otherwise the
     desktop could go before the game.
  5. *Four times a second.* systemd writes "max" back whenever it changes another setting of the game's group, and KDE changes the game's share of the processor with every change of the window in front.

  **No program takes the last of the memory.** With the first part alone the picture still stood still in the last seconds. When the swap is full, the kernel can only take the files that programs read, among them the game's, and it takes them again and again for
  3 to 11 seconds before it ends a program. So the program looks at the apps when less than a tenth of the swap is free:
  1. *Which app.* One that is growing now. As long as something is left it also has to have taken at least half of what went away in the last ten seconds, and when nothing is left, a quarter. Among several it is the one that grows most and has grown most since half of the swap was used;
     its growth of the last ten seconds counts twice (it is squared). The fastest one alone can be a browser that opens a page while something else has filled the memory for minutes, and the one that has filled it can be quiet by now.
  2. *When.* When it has grown by more in about ten seconds than what is left. What is left is the free swap (less what zram needs to hold it) and the memory that can be had without the files that are mapped into the memory of the played games and of KDE, as program code is.
     The game's part is read from one of its processes, the one with the most files (`RssFile` in `/proc/PID/status`, the number that a task manager shows as well), because the others map the same ones. The number of the control group is no help: a file counts for the group that read it first, and at the second start of a game that is the group of the first, or Steam's.
     What the kernel has just taken of these files still counts as in use, and half of it is forgotten every two minutes. What the game has given back itself does not count: its address space gets smaller then (`VmSize`), and it does not when the kernel takes a file. It is also never more than what the kernel has taken of all files since the last look (`pgsteal_file`),
     because a game can keep the addresses, or put another file in the place of the first. All this is counted for each process: a launcher that has lost its files does not count beside the game, what has come back to the game is not missed by its helpers either, and a process that has ended misses nothing.
  3. *How much.* What is left, and no more (`memory.max` and `memory.swap.max` of its group), but never less than a 512th of the memory. An app that needs less than that lives on. One that goes on is ended by the kernel at this limit, while the game still has its files.
     Four times a second the limit is set again when more or less is left for another reason: another program was closed, or the kernel has put idle programs into the swap. If the kernel goes on taking files of the game for half a second after that, the next app that fills the memory gets a limit too, and so on.
  4. *Until when.* It goes away when an eighth of the swap is free, when twice of what the app had grown by is left, when no game is played, and after a minute, but not as long as nothing is left. If the memory runs out later, the app that fills it then gets a new one. A limit that somebody else has set is not touched.
- **Rejected alternatives and why:** (the measurements are in the [record](../evidence/fixes/memory-shortage/README.md))
  1. *A right to memory for the game or the desktop* (`memory.low`). At best it shortened the stop to about a third, and in four of the runs with a large game the kernel ended the game.
  2. *Other settings of the swap* (`vm.swappiness` 60 and 180). No better than today's within the spread of the runs.
  3. *The kernel's rule for a working set that no longer fits* (`min_ttl_ms` of MGLRU). At 1000 ms it shortened the last seconds. But where everything together needed a fifth more than the memory and nobody had to be ended, the kernel ended the game in one of five runs, with 0.9 of the 4 GB of
     swap free.
  4. *systemd-oomd's rule for a full swap.* It waits until less than a tenth of the memory can be had, and counts the files that the game reads as memory that can be had. On a whole TGOS it came in time in one of three rounds.
  5. *Another program that ends programs early* (`earlyoom`). It chooses among the person's programs by a threshold of free memory, also where nothing is growing. Here an app has to be growing by more than what is left, and it ends only if it goes on.
  6. *A limit for every other program from the start of the game.* This gave the best pictures where it worked: no late frame at all in most situations. But a program at its limit is slowed down and not ended. When the game then read many of its files
     again, one of four runs lost 55 of 100 seconds, and without the part that made room for files all four did. It also had to decide for each program how much it may have, and reviews found many faults in it. Two versions are kept in
     [tried/](../evidence/fixes/memory-shortage/tried/).
  7. *A limit once the game waits for memory.* Too late: at that moment its files are gone already.
  8. *The same limit with a fixed amount, a 128th of the memory more, for the app that grows fastest.* It worked against a program without end. A review showed that it can end a program that fits, while the swap is full of what nobody uses and gigabytes can be had. In a small VM it ended one that took 6 % of the memory in five of five rounds.
  9. *What is left, counted once, with the kernel's "active" files as the ones that the game is using.* The kernel called between 0 and 1,403 MiB of a game's files active, of 1,638 that the game read every second, so the limit was up to a gigabyte too high and the game lost its files. And a limit that is not
     set again ends an app that would have had room, when the kernel moves what is left from the swap into the memory.
  10. *What is left, counted again and again, with the files that the game has at that moment.* With each file that the kernel took from the game the limit grew. On a whole TGOS the game lost 6.1 and 2.9 s in two of four rounds. Counted with the largest number of files of the last minutes
     instead, the loss was gone, but files that the game had given back itself, at a change of level, still counted, so an app that would have fitted could be ended.
  11. *The game's files from the numbers of the control groups,* as all of the person's apps less the other apps, and what the kernel took from the groups' own count of it. It was wrong when Steam ran under another name, when an app had been started before, and when a game gave files back while it read others.
     A leak slower than 4 MiB each second never reached its limit, because it got a new one each minute.
  12. *The list of a game's mapped files* (`/proc/PID/maps`). It would say more, but reading the memory map of a running game is what a cheat does, and an anti-cheat may take it for that. We read only the sizes that every task manager reads.
  13. *The first part without a program,* in the unit file of Steam's games. A game that needs nearly all the memory would be ended by the kernel where it only stutters today, and the PC could not sleep with some games open.
- **Consequences:** 
  - A program that needs more than there is ends a little earlier than before, and KDE names it in its notice. That can be a browser. In `reads` all together need a little more than the 8 GB and the full swap have. Without the change nobody was ended, and the game stuttered for as long as the browser stayed. How much differs from machine to machine: 0.6 to 29.0 s lost in 70.
    In the last run the browser was ended in one of the five rounds, and in the other four nobody was ended and the game lost at most 0.09 s; the setting without the change did not run beside it. In the run before, the browser was ended in two of the five rounds, and the game lost 0.15 and 0.22 s; in the other three nobody was ended, and it lost 25.8 to 26.8 s, as without the change (21.4 to 29.0 s). On the two machines on which the game lost least without the change, versions on the way ended the browser in every round. We accept that a browser can be ended where the game would only have stuttered: at that point the running game counts more.
  - In `tight`, where everything needs a fifth more than the memory and nobody has to be ended, more of the game's files are read again instead of its memory. When it was measured last, that was no worse than before (0.0 to 0.5 s lost against 0.4 to 1.2); in earlier ones it cost a few short stops more.
  - The app that gets a limit is the one that fills the memory last, and ending it does not always help. In `over` everything else needs more than there is, and a small leak was ended although the shortage stayed.
  - The other programs go into the swap earlier. On a whole TGOS the panel needed up to 2.5 s to answer once (4.0 without the change), and the browser's picture stood still for up to 335 ms (525 ms without), longer than without the change in two of the six rounds.
  - The program runs only while a game does. It took 0.4 to 1.0 % of one processor core and up to 13 MB of memory.
  - What a game keeps out of the swap no other program can have. A game that is only left open gives it back after five minutes.
- **Not covered:** games that Steam did not start through systemd (Heroic, Lutris, Steam as a Flatpak), a Flatpak program that was added to Steam, and programs outside of the person's apps, such as a VM of the system or a container of root: they get no limit, and the kernel ends them
  as before when nothing is left. The same goes for a program that spreads its memory over four or more groups that grow alike, because none of them has taken more than a quarter. An app that takes less than about 0.4 MiB each second on a PC with 32 GB (half of that with 16) gets no limit. When a game loads a level, gives files back and reads new ones while the kernel takes files, some of what it gave back counts as taken, and an app that would have fitted can be ended (20 of 100 made-up changes with new files at 300 MiB each second). Files that a game has mapped and no longer needs count as in use; with a full swap an app could be ended although these could go. In the first seconds of a shortage the kernel takes files of the game although the swap still has room, and the limit comes later (KI-328). At the first moment in which it takes memory back it can end a program, also the game, with nearly all of the swap free (KI-329). A game that goes on drawing behind other windows counts as played. To be without it: `systemctl --user stop tgos-game-memory.service`, then `systemctl --user mask tgos-game-memory.service`.
- **Evidence:** E-561 (small VM), E-562 (a whole TGOS), E-563 (the unit on the image's systemd), [record](../evidence/fixes/memory-shortage/README.md), `tests/test_game_memory.py`. Eight reviews of the versions on the way tried to break it, and what they found is repaired, but for one rare case at a change of level ([list](../evidence/fixes/memory-shortage/README.md#what-the-reviews-changed)).

### D-379

**What should happen where no document said it, from the 24 combined cases (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10 (E-720). The sentences are rules for documents and later changes; what is tested of each stands in [the record](../evidence/together/README.md).
- **Context:** in six of the 24 cases ([record](../evidence/together/README.md)) no document said what should happen. Two of them are decided elsewhere: closing the window ends an attestation without a network ([D-375](#d-375)), and a version is taken back by a new one
  with a higher number ([D-304](#d-304)).
- **Decision:**
  1. **The verifier cannot be reached (case 08).** A game or its server gives no new approval without a fresh result. An approval that it has given stays good until the result behind it expires, and no longer. "Cannot be asked now" is told as such,
     never as a failed check. TGOS's own pages do this already.
  2. **Proof instead of request (case 09).** Where the initrd records the state, a remote pass of IO-1 already rests on the record ([D-331](#d-331)). Only the report of 0.1.6 to 0.1.8 is still believed, until 2027-01-21. Who wants the proof from
     those as well asks for K-13 too: `tgos verify-result --require-pass IO-1 --require-pass K-13`.
  3. **A PC that runs a version which was taken back (case 10)** learns it by the next update, not by a list. A game that cannot wait raises its minimum release ([D-131](#d-131)), and its refusal then names the release.
  4. **Saved reports (case 11)** keep their date and do not name the mode of their start, except where General mode is the reason. The page shows no saved report as the state of now.
  5. **A shared screen (case 18).** Every notice must be fit for a stranger's eyes: no account name, no home directory, no serial number, no address. It may name the game, the model of a disk and a keyboard. A test holds each program that shows one to it.
  6. **A kind of hardware that nobody has tried (case 24)** does not hold a release. Its claim stays "not shown", in the notes of the version by name ([D-370](#d-370)) and on the page for [1.0](release-criteria-1.0.md).
- **Rejected alternatives and why:**
  1. To let the last good result count while the verifier is away, for a day. A PC that was changed in that day would play on, and switching the verifier off would be the way to do it.
  2. A signed list of versions that were taken back, asked for once a day. It would be one more key and one more file to keep, for what the daily update does.
  3. To hide every notice while the screen is shared. TGOS cannot see that for every program that records, and a warning about a failing disk would be lost.
- **Consequences:** a server that follows point 1 lets nobody new in while its verifier is down. That is its operator's risk to plan for; TGOS cannot take it away without making the check worth less.

### D-281

**Work on a PC that people use has a memory limit that the kernel enforces (2026-12-22)**

- **Status:** accepted, in use for the work on the development PC. UNIT: with stand-ins for systemd, podman and QEMU.
- **Context:** the rule since 2026-12-15 is 8 GB for all of the project's work on that PC. On 2026-12-22 a script of ours, which only read the journal, took 27 GiB during a game (E-560, KI-326). The lab kept to its limit, but its VM
  held 6 GiB at that moment, and the scripts gave every VM `oom_score_adj` -900, so the kernel would have ended the programs of the person at the PC before it.
- **Decision:**
  1. Every command there that could hold more than about 200 MB runs through [tools/capped.sh](../tools/capped.sh): 1 GiB unless told otherwise, 4 GiB at most, no swap, in a systemd scope of its own. The limits of all
     that run add up to 8 GiB at most, the lab's included, and to 1 GiB while a game runs; a command that does not fit any more is refused. Their common group, `tgoswork.slice`, has that limit too. The scope reads both limits back from the
     kernel before the command starts, and does not start it without them.
  2. The lab gets 7 GiB (or 70 % of the memory when that is less) without swap, where it had 70 %; that leaves the 1 GiB for commands. `build`, `start`, `again` and `run` refuse while a game runs, and the first three while commands of `tools/capped.sh` hold too much.
  3. A VM waits there until a quarter of the PC's memory stays free beside it. It waits and does not shrink: a VM whose size follows from the programs that are open on the PC would make two runs of a test incomparable.
  4. When memory runs out, the project's programs go first: `oom_score_adj` is 1000 for commands and for the lab, and 600 for its VM. A person's programs have 200, some pages of a browser 300.
     When only the lab reaches its own limit, the VM is its biggest program and goes first, whatever these numbers say.
     On machines that are the lab's own (GitHub's) the VM stays at -900, because there the VM is the test.
- **Rejected alternatives and why:**
  1. A sentence in the rules alone (at that time in CLAUDE.md, now in CONTRIBUTING.md). That is what the rule was.
  2. A limit on the whole scope of the app from which the project's commands are started there (the Claude app). It would also hold for a command that forgets `tools/capped.sh`. It is a setting in a personal account, so it can only be made by hand, and this decision does not rely on it.
  3. No work on that PC at all. Some tests need its TPM, its graphics card or its boot. It was decided on the same day that the PC may still be used.
- **Consequences:** a second VM beside one of 6 GiB waits. The release run of 0.1.8 used 6.2 GiB at most in a lab of 8 GiB; no release run with 7 GiB is on record yet. Release runs need the PC without a game, or GitHub's machines. A command that forgets `tools/capped.sh` has no limit, and a program that systemd or podman starts for a command
  (a new unit, a container) has its own group and not this limit. A lab or a command that is running when a game starts goes on; the rule to stop it is still a sentence.
- **Evidence:** E-560, [record](../evidence/physical/memory-shortage-2026-12-22.md); `tests/test_shared_pc_memory.py` (planted faults, all noticed). An independent reviewer broke the first version in eight places and the second in four: among them `systemd-run` replaced `$1`
  and `${d}` in the command's words, which would have made `rm -rf "${d}"/*` into `rm -rf /*`.

### D-282

**When the kernel ends one process, Steam and its games go on; other apps end as a whole (2026-12-23)**

- **Status:** accepted, for the version after 0.1.10. VIRTUAL, with stand-ins for Steam and a game (E-562).
- **Context:** when the memory is used up, the kernel ends one process. systemd then ends everything else that the same app had started, because its setting for that (`OOMPolicy`) is `stop`. KDE puts each app in a group of its own, so one page of a browser takes the browser with it, and a helper of Steam's
  takes Steam and with it the games (KI-327).
- **Decision:** `OOMPolicy=continue` for Steam and for each game that it starts, and systemd's default for everything else. It holds for Steam as KDE starts it, from its own icon or at the login. A Steam that was started by a game's desktop icon or from a terminal is part of a unit with another name and still ends with its helper; its games have the setting all the same.
- **Rejected alternatives and why:**
  1. *`DefaultOOMPolicy=continue` for all of a person's apps.* A browser would lose one page and go on. But KDE's notice "Memory Shortage Avoided", which names the app and has a button to start it again, comes only when systemd gives the unit the result `oom-kill`, and with `continue` it does not. An editor
     would vanish without a word. The part of an app that is left would also keep its memory (read in the sources of systemd 262 and Plasma 6.7; the two results were seen in a whole TGOS, E-562).
  2. *`continue` for all, with a notice from TGOS.* It would replace a part of KDE that works with one of our own that has to run all the time.
- **Consequences:** a program that takes all the memory is ended with everything that its app had started, and KDE says so. A stand-in for Steam and one for a game went on when the kernel had ended one of their processes (E-562). Whether the real Steam goes on without each of its helpers, or starts them again, was not tried.
- **Evidence:** E-562 (one process of a group is ended in a whole TGOS), E-563 (the settings on the image's systemd), `tests/test_game_memory.py`.

### D-285

**A protected layer under the kernel, like Windows' memory integrity: wait for upstream (2026-12-23)**

- **Status:** accepted. Nothing of it is in the image or planned for 1.0. The trial behind it ran in throw-away VMs only (VIRTUAL).
- **Context:** the question was how big a task such a layer would be. On Windows a small hypervisor (VBS) keeps the kernel's code from being changed even after the kernel itself is broken into; several anti-cheats ask for it (`WIN-7`, `WIN-8`,
  `VAN-2`, `FCT-3`). TGOS's protections (lockdown, signed modules, the BPF policy) are all part of the kernel, so whoever controls the kernel can turn them off.
- **Decision:** wait. TGOS writes no hypervisor, carries no patches for one, and claims nothing like it. The question opens again when one of these happens:
  1. The Linux kernel (not a branch) has KVM's no-write and no-execute attributes for guest pages **and** VM planes, and a series for *Linux* guests uses them to protect kernel code. (Since [D-286](#d-286) also: a right to execute for the kernel alone.)
  2. A layer that keeps the PC's devices with the running Linux, as pKVM for x86 does, protects the host kernel's code too, on Intel and AMD.
  3. An anti-cheat vendor says in writing that it accepts a named Linux layer. Without that, the main use of it for TGOS is missing.
- **Why, in the order of weight:**
  1. **A layer that only locks memory is not enough.** With one made of the unchanged KVM and QEMU, a stand-in for a broken-into kernel could no longer change the bytes of the kernel's code or constants. It still ran changed code, by pointing the page
     tables at a copy; it still ran new code from a data page; and it still switched a security setting off (E-571). A real layer must also decide what the processor may *execute* and watch the page tables. KVM gives user space no such control today.
     Settings that lie in data stay open with any layer that guards code only.
  2. **The kernel changes its own code again and again in ordinary use.** A whole TGOS with a sealed kernel stopped in both runs: each time when it went to sleep, and also when a scheduler of `sched_ext` was loaded, when the desktop started, and twice during an ordinary command that changed no code itself when it was watched (E-572). None of that was an attack. A layer must let these changes through and check each one. Microsoft's patches name such a check for Linux, but in the public code for KVM it is empty (E-570).
  3. **A gaming PC would have to become a guest.** All upstream work protects a guest from itself, with a trusted Linux below. The graphics card would be passed through, and its DMA is outside the protection ("Upstream work not planned for now",
     KVM's maintainer, November 2026).
  4. **Anti-cheats refuse virtual machines** (in writing: Riot, and since E-578 also Epic, whose client part "does not support virtual machines", and FACEIT, which by a second-hand source lists them among the reasons for a ban; EA names them as a way to cheat), and those that ask for VBS mean Microsoft's. TGOS never hides that it runs on a hypervisor, so such a PC would read as a VM. TGOS's own local verdict
     would be `met_on_virtual_tpm` at best.
- **What it would cost:** the layer itself, small next to the rest. For the one that only locks memory no loss of speed was seen in a VM (E-573; up to about 4 % would have stayed hidden). The rest is the work: a hypervisor of its own that starts before Linux and is measured, the check of every change of kernel code, sleep, and
  graphics drivers. That is years of work for a team, a guess from the size of the public projects (BlueRock's patch for one kernel version has 42,635 lines), not a measurement.
- **Rejected alternatives and why:**
  1. *Write a hypervisor.* See above; and a fault in it would be worse than its absence, because it stands above everything.
  2. *Take Microsoft's VBS on KVM.* An unmerged proposal, for guests, and its seal does nothing yet. It was read, not run: an automatic safety check of our tools refused to build its QEMU, and we left it at that.
  3. *Take pKVM for x86.* The best one to watch: it keeps the devices, and it is part of the signed kernel. But it is out of tree, for Intel only, off by default, and it leaves the host kernel's code writable.
  4. *Xen or Qubes.* Xen trusts the system that owns the devices, so it does not solve this problem.
  5. *BlueRock's patches on NOVA.* They do lock Linux's code. They are for Linux 6.12.52 and do without kprobes, ftrace and loading modules later in their strict setting. A design to learn from.
  6. *Microsoft's own hypervisor under Linux.* Its licence asks for an Azure agreement.
  7. *Drop the idea for good.* Upstream moves: KVM's maintainer presented a way to merge the parts in November 2026.
- **Questions that were asked, and what is known:** Secure Boot and trust: a layer loaded before Linux would need its own signature and its own place in the measured boot; today's check MB-2 would refuse it (inferred from the code), and it would not notice one that Linux
  starts itself. Game speed: no measurement of any such layer under Linux exists; tests of Windows' layer on processors with hardware help show about 2 to 6 % lower average frame rates, and about 10 % in the worst game of one test with VBS on, which does not say whether memory integrity was on (other people's figures, [survey](../evidence/kernel-layer/survey.md)).
  Sleep: a sealed TGOS in a VM stopped both times when it went to sleep (E-572); on a real PC nothing was tried, and reports from Xen are mixed. Graphics: amdgpu behaves differently as soon as the processor reports a hypervisor.
- **Consequences:** [architecture.md §8.1](architecture.md#81-the-structural-gap-no-hypervisor-enforced-kernel-integrity-on-bare-metal-linux) stays true. What TGOS can do meanwhile is what it does: keep the kernel from being broken into (current kernels, the short list of modules, lockdown), and say plainly what a vendor does not get.
- **Evidence:** E-570 (the public code, read), E-571 (the trial), E-572 (a whole TGOS), E-573 (the cost), [record](../evidence/kernel-layer/README.md), [survey](../evidence/kernel-layer/survey.md).

### D-330

**A start without TGOS's mark is not met: K-10 is unknown there (2026-12-23)**

- **Status:** accepted and built (E-640, UNIT on VIRTUAL vectors), for the version after 0.1.10. It amends [D-009](#d-009) and [D-106](#d-106).
- **Context:** K-10 compares the kernel and the initrd with the published lists, and it did so only when the measured line carries `tgos.mode=protected`. Without that
  word it said `n/a`, and `n/a` does not stand in the way of `met`. The line belongs to whoever has root's rights on the PC. So a PC with an exchanged initrd, or
  with an old kernel that is still validly signed, had only to leave the mark out and keep every other option: the verdict was `met`. Review RB-1 had found this, and D-106 left it open.
- **Decision:** K-10 is `unknown` on every start whose measured line does not carry the mark: General mode, no `tgos.mode=` at all, another distribution, and no measured line. An unknown
  check that counts makes the verdict `not_met`, as always. The text says what is not known, and what to do. PM-2 stays `n/a` there.
- **Why this is the honest answer:** the verdict says that the platform is in a known state. On such a start the verifier does not know which initrd ran, and the initrd runs before everything that it
  could look at afterwards. "Not applicable" claimed more than was known.
- **Who loses a `met` by it:** General mode was `not_met` already (it asks for no lockdown and no IOMMU). A stock Bazzite or Fedora whose line carries all the options that Epic publishes was
  `met` until now and is not any more. That is right for TGOS's verdict: it has no list for their initrds, which are built on each PC. It says nothing about Epic's own service, and
  the 12 checks for Epic's published list still show on their own whether each requirement is met.
- **Rejected alternatives and why:**
  1. Judge the kernel and the initrd whenever the kernel is one of TGOS's (D-106's first alternative). TGOS's kernel is Bazzite's: whoever exchanges the initrd would start another signed kernel.
  2. A third state between `met` and `not_met` for "met, start not known". Every program that reads the verdict would have to learn it, and one that does not would take it for a yes.
  3. Leave it to `tgos verify-result --require-baseline 1`, which asks for PM-1 and so refuses such a start since [D-215](#d-215). A relying party that reads the verdict alone still gets a wrong yes.
- **Consequences:**
  - A start without TGOS's mark no longer hides which kernel and initrd ran. Which *system files* run is a different question: K-11 shows it and does not count
    ([KI-314](known-issues.md)).
  - A verifier older than this still says `met`. The verifier decides, so relying parties have to update theirs.
  - In the dashboard and in `tgos why` the start files of a General-mode start stand as "not checked", with the restart as the way back.
- **Evidence:** E-640, [record](../evidence/judge-strictness/README.md), `tests/test_start_without_mark.py`, `tests/test_boot_files.py`.

### D-331

**The TPM's record decides about the IOMMU and the BPF LSM; the PC's own report no longer makes a pass (2026-12-23)**

- **Status:** accepted and built (E-641, UNIT on VIRTUAL vectors; the published initrds were read), for the version after 0.1.10. It amends [D-219](#d-219), and [D-121](#d-121) where K-13 took over K-11's conditions.
- **Context:** a remote pass of IO-1 (IOMMU) or K-5 (BPF LSM) needs the option on the measured line and a report of the running system. Root writes that report, so a PC whose IOMMU is off in the firmware
  could say that it is on (seen in a VM, [E-477](../evidence/posture/e477/README.md)). The initrds of 0.1.9 and 0.1.10 write the true state into PCR 11 before any program of the installed system runs, and
  [D-219](#d-219) lets that state decide. But it asked for the mark `pins_deployment`, which means that the initrd also proves the system files. No release has that mark, and [KI-314](known-issues.md) is why.
  So the record was there, and no verdict read it. A PC could also start an old published initrd that writes no record, and then pass on its report.
- **Decision:**
  1. `boot-files.json` says of each initrd whether it writes this record: **`records_state`**. `tools/bootfiles.py` and the image build read it from the initrd itself: it holds the program that writes a word of version 2 or later, its
     unit, and the link that starts it. K-13, and with it D-219's rules, need this mark. K-11 still needs `pins_deployment`. KI-314 is about files that change after the measurement; the kernel's own
     state was measured before that.
  2. In remote attestation, a pass of IO-1 or K-5 that rests on the report becomes `unknown` when the initrd is known and no record could be read. `unknown` counts as not met.
  3. **PCs with 0.1.6 to 0.1.8 are not locked out at once.** Their entries carry a day, `report_refusal`: until 2027-01-21 their report is believed as before, and the text names the day. From that day on it is not. 0.1.9 has
     been the stable version since 2026-12-22, so everybody had 30 days ([D-183](#d-183) used the same period).
  4. An entry with neither mark is never believed. So a list that forgets to say it is strict, not lenient.
  5. The record counts only on a line with `systemd.import_credentials=no`. Without that word systemd takes units from the firmware's strings in the initrd too ([KI-146](known-issues.md)), and then the published
     initrd alone does not say who wrote the record. K-6 does not count that the word is missing, because 0.1.8 and before do not have it ([D-122](#d-122)); every version whose initrd writes the record has it.
  6. A record that is there and does not show the state (a field that the initrd could not read, IOMMU groups of a type that is not a translated one) is no pass either: the report must not win against the record. Two open
     points keep the pass of D-219, with the basis `measured+attester-reported`, and IO-1 names them: a PCI device without an IOMMU group, because the firmware of an honest PC can leave one out of its table and nobody knows how many do, and
     an AMD APU's GPU whose driver was not ready.
  7. `tgos status` on the PC itself asks its own kernel. Without a record nothing changes there. A record that contradicts a check fails it, as before.
     When the kernel's IOMMU groups cannot be read, IO-1 is unknown there too: the command line only asks for the IOMMU (E-646).
  8. A record that no IOMMU ran is a warning in IO-2 as well: without an IOMMU nothing is flushed strictly (E-646).
- **Rejected alternatives and why:**
  1. Wait for `pins_deployment`. It waits for a review that has no date, and it proves something else.
  2. Refuse the report of 0.1.6 to 0.1.8 at once. Every PC that has not updated for a day would lose its `met`, with no warning.
  3. Leave the choice to relying parties, who can ask for the basis `measured`. The default has to be the strict one.
  4. Count K-13. It also fails on things that Epic does not ask for (D-219's first alternative).
- **Consequences:**
  - With 0.1.9 or 0.1.10 a remote pass of IO-1 and K-5 now has the basis `measured`: the TPM's quote holds it. PCR 11 or systemd's log withheld from the verifier means no pass.
  - A device without an IOMMU group is not refused. The check says that it is there.
  - Devices that appear after the initrd looked are still not covered, and K-5's record is from the start.
  - Judge and lists belong together: an older `boot-files.json` with this code says `unknown` for every remote IO-1. They are in one package.
  - Developer builds get the mark from the build, which reads the initrd it just made.
- **Evidence:** E-641, [record](../evidence/judge-strictness/README.md), `tests/test_own_report.py`, `tests/test_measured_state.py`, `tests/test_own_initramfs.py`.

### D-332

**A GRUB with published flaws can be refused from a day on; the day is set after a repaired one is stable (2026-12-23)**

- **Status:** accepted and built (E-642, UNIT), for the version after 0.1.10. **The day is 2027-01-22**, set later on 2026-12-23, when 0.1.10 with GRUB 2.12-84 became the stable version. It amends [D-183](#d-183).
- **Context:** GRUB 2.12-81 and 2.12-83 lack 16 published fixes, two of them for flaws that run code under Secure Boot (D-183). Such code can write PCR 8 and PCR 9 as a good start would. K-1 accepts these builds, and SB-5 only
  shows it. D-183 left the refusal to a later decision, 30 days after a stable version with GRUB 2.12-84 at the earliest. 0.1.10 is to be that version.
- **Decision:**
  1. An entry of `grub-allowlist.json` that names missing fixes can carry `refusal`: the first day, the release that brings the repaired GRUB, and the day on which that release became stable. A first day that is less than 30 days
     after that is an error, so the list cannot be written too early by mistake (`src/tgos/policy/refusal.py`; D-331 uses the same rule).
  2. From that day on K-1 fails such a start and says why and what to do. Before it, SB-5 names the day. The dashboard's plain words for SB-5 name it too (E-631); once the day has come, the simple view tells it with K-1, and no longer as a note.
  3. The day is the verifier's, in UTC. A PC that judges itself uses its own clock. That is no weakness beyond the known one: a local result convinces nobody else.
  4. Where several lists are installed, the earliest day counts. A refusal in the judge's own list that cannot be read stops the judge; in an additional list it makes SB-5 `unknown`.
  5. `tools/refvalues.py grub-refuse --release VERSION --stable-since DAY` writes the field for every listed build that lacks fixes. It is a task of the [roadmap](roadmap.md) for the day on which 0.1.10 becomes stable, and the
     change is then one of data alone.
- **Rejected alternatives and why:**
  1. Write a guessed day now. If 0.1.10 is late, PCs would be refused with nothing to install.
  2. Let the judge count the 30 days from a release's date that it looks up. A verifier fetches nothing (D-119's reason), and the day has to be the same for all.
  3. Take the builds out of the list. K-1 would then say "unknown GRUB", which sends people to look for a manipulation.
- **Consequences:**
  - Until the day, "a boot loader with known flaws" stays an open gap. SB-5 shows it.
  - Some PCs may not get the new GRUB: with Secure Boot on and without Microsoft's certificate of 2023, bootupd refuses the update (KI-260). [D-217](#d-217) repairs that since 0.1.9 (seen in a VM, not on a PC), and
    K-1's text says what else helps. How many PCs that are is not known.
  - Fedora PCs are judged by the same day.
- **Evidence:** E-642, [record](../evidence/judge-strictness/README.md), `tests/test_refusal_dates.py`, `tests/test_grub_fixes.py`.

### D-333

**IO-1 asks for the word that keeps cards from sending ready-made addresses on AMD PCs; `pci=noats` stays off the line (2026-12-23)**

- **Status:** accepted and built (E-645: the judge UNIT, the kernel's part VIRTUAL and read in the source), for the version after 0.1.10.
- **Context:** the IOMMU keeps a card from the memory of a game. With ATS (Address Translation Services, a part of PCI Express) a card asks the IOMMU for an address once and then sends ready-made addresses, which the IOMMU passes on
  without a check. A card made for cheating can claim ATS. On AMD PCs `amd_iommu=force_isolation`, which our line has, makes the driver ignore the claim, but IO-1 did not ask for the word. On Intel PCs the driver allows ATS to a card
  in a slot only where the firmware lists the slot (table ATSR).
- **Decision:**
  1. IO-1 fails a line without `amd_iommu=force_isolation`. Every version since 0.1.6 has the word, so there is no day to wait for.
  2. A remote PC's word about its processor counts for nothing here, as for `intel_iommu=on`. A PC that judges itself and has an Intel processor does not need the word.
  3. The line of Protected Gaming Mode stays as it is. `pci=noats` would refuse ATS on Intel PCs too, but devices inside some Intel processors need it, and their firmware says so. Intel's maintainer of the driver wrote that such a PC can then fail to
     start, above all because of its graphics; the repair that was proposed is in neither Linux 7.3 nor 7.4. The development PC lists such a device.
  4. Intel PCs whose firmware lists their slots stay an open gap ([KI-374](known-issues.md)). IO-1 passes there and says so.
- **Why in IO-1:** Epic's text asks for an IOMMU without passthrough and does not name ATS. A card that hands in its own addresses has a passthrough of its own, which is what the requirement is there to prevent. The check's text calls ATS by its name,
  so that nobody takes it for Epic's wording.
- **Rejected alternatives and why:**
  1. `pci=noats` together with `intel_iommu=sm_off`, the mode in which the hardware gives ATS to such devices by itself. It is what the proposed repair does. But it changes how the IOMMU works on every newer Intel PC, and nobody here can try that on more than one.
  2. Refuse ATS at the slots alone (`pci=config_acs=`). An honest card that uses ATS would then send addresses that are refused, and would fail.
  3. Fail Intel PCs whose firmware lists their slots. The record of the start does not say which PCs these are, and their owners could do nothing.
- **Consequences:** whoever took `amd_iommu=force_isolation` off the line of a TGOS PC by hand is not met any more; `ujust tgos-restore-parameters` puts it back. The exemption for an AMD processor's built-in graphics stays (DV-R08).
- **Evidence:** E-645, [record](../evidence/ats/README.md), `tests/test_ats.py`.
### D-286

**A layer under the kernel, second round: still wait, and what upstream must have (2026-12-23)**

- **Status:** accepted. It adds to [D-285](#d-285) and makes the first of its three events stricter. Nothing of it is in the image. All trials ran in throw-away VMs (VIRTUAL).
- **Context:** D-285 said to wait, and left a question open: a layer has to let the kernel's own changes of its code through and to know for each whether it is right. Without an answer a whole TGOS stopped at its desktop and at every sleep (E-572). The second question was whether anything upstream, or any setting of
  today's kernel, moves this forward now.
- **What was found:**
  1. **"Is this change right?" could be answered for every change that the checking layer met in our list of short things, but one.** (It stopped the VM at that one, so the scheduler's later changes were not judged.) The signed kernel file lists the places and, for its switches, both states (E-574). A layer that checks each change by that list stopped changed code, and a whole TGOS went through its desktop and a sleep under it, in one run (E-575, E-576). No cost was seen in a VM while nothing
     changed; what a check costs was not measured. Three limits: for a changeable call the list names no target; it cannot tell *who* turns a switch; and at a breakpoint that is left behind the kernel goes where a list in ordinary memory says.
  2. **One kind of change cannot be answered that way:** a jump to code that the kernel makes while it runs (the function tracer, kprobes, BPF programs on a function). It stops a scheduler of `sched_ext`. A real layer must check such code when it becomes executable.
  3. **The right to run code matters as much as the right to change it.** With KVM patches that no released kernel has, moved code and new code were stopped too, in a computed PC (E-577). With them, loading a driver becomes impossible until the layer knows each driver's code. And a kernel that is broken into can still run code from a *program's* page, because
     the patches forbid running a page to everybody or to nobody.
  4. **Upstream has not moved closer** (E-578): what was prepared for Linux 7.5 has neither the attributes nor VM planes.
- **Decision:** wait, as in D-285. Its first event is stricter now: the attributes for guest pages must come with a right to execute **for the kernel alone** (Intel's MBEC, AMD's GMET), next to VM planes and a series that protects a Linux guest with them. Without that right, a program's page is a way around the layer. It is needed and not enough: moved page tables and the control registers need an answer of their own (D-285, reason 1).
  `lab/kernel-layer/rules.py` and the modes `check` and `guard` stay as lab tools: they hold the answer to "how would you know?" for the day when a layer exists.
- **Rejected alternatives and why:**
  1. *Put the checking layer into TGOS now.* Linux would have to run as a guest: the graphics card passed through, and anti-cheats that refuse virtual machines. Easy Anti-Cheat for Linux v2 has refused one in a public report, and Epic writes that its client part does not support them (E-578). It would most likely lose Fortnite, the one title that is fully verified, and probably others, to win a protection that, as far as we found, no vendor asks a Linux PC for.
  2. *Carry the KVM patches in TGOS's kernel.* They serve guests only, and TGOS uses Bazzite's signed kernel; an own kernel is outside this project's means.
  3. *Leave out what the list cannot explain* (the function tracer, kprobes, BPF on functions), as Microsoft's kernel for such a layer does. TGOS's own policy is made of BPF programs, and Easy Anti-Cheat for Linux v2 requires a kernel that lets them guard it.
  4. *Switch on more of the kernel's own protections and call it a match.* All of them fall with the kernel. Those worth a trial are listed in the [survey](../evidence/kernel-layer/survey-2.md), each with what is known of its price.
- **Consequences:** the gap stays open, and what a layer would need is known more exactly. One idea for the kernel itself came out of it: the switches of the security modules' hooks could be read-only after the start, as others are; the kernel leaves them changeable. It was not proposed to anyone.
- **Evidence:** E-574 to E-578, [record](../evidence/kernel-layer/README.md), [second survey](../evidence/kernel-layer/survey-2.md).
