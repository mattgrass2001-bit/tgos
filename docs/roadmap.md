# TGOS roadmap

**As of 2026-12-22.** This is the list of what comes next, in order of priority. Each task says when it is done. A task
is done only when its acceptance criteria hold and the evidence is linked (see [CONTRIBUTING.md](../CONTRIBUTING.md)). When a task is
done, record it in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, update [status.md](status.md), and remove the task
here or move the next one up. Open problems without a task yet are in [known-issues.md](known-issues.md). Made
decisions are in [decisions.md](decisions.md).

Tasks marked **by hand** cannot be finished by automated work alone: they need root on the development PC, the real hardware,
a game account, a signing key, or a decision that is still to be made.

## Next tasks, in order

### 1. Finish the restart tests and run them on the real PC (E-070) — by hand for the last step

The tests of [physical-validation.md](physical-validation.md) that need a restart have not been run on any real PC.
A tool that runs them all as one command is written but unfinished, on `dev` since 2026-12-15 (`lab/suite/physical_restarts.py`;
the safety review's findings are changed in code, UNIT, E-175). It was rehearsed once in a lab VM on 0.1.7 and 0.1.8
(VIRTUAL, E-175, [record](../evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)), before one later change (E-179,
UNIT). [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md) says what is left and how to rehearse it in the lab.

Done when:
- every finding of the three reviews is applied or answered in the hand-off file, and an independent reviewer who did not
  write the fixes has read the final diff;
- the final version passed a whole series in a lab VM, and a series with one change left out failed where it should
  (VIRTUAL, evidence linked);
- every bad case of `lab/suite/provoke_restarts.py` ran, and afterward `/etc`, `/boot`, the GRUB environment and
  `/var/lib/tgos` were as before, apart from the results the tool writes (VIRTUAL, evidence linked);
- `lab/suite/physical.py` (the tests without a restart) ran again on the real PC after its refactoring, with no restart
  and with the results of E-067 or an explanation of each difference (PHYSICAL);
- the work has reached `main` (on `dev` since 2026-12-15; *later:* on `main` with 0.1.9), and the hand-off file is deleted with the E-070 record;
- **by hand:** the series ran on the real PC, and the results are recorded as E-070 (PHYSICAL).

### 2. What 0.1.8 left open

0.1.8 was released on 2026-12-15 ([status.md](status.md#versions)). Its release run passed every step (E-144, VIRTUAL). Done with it:
the update from 0.1.7 with a locally layered package and what such a PC does when `stable` goes back (E-145, VIRTUAL; KI-09), the EK
check of the released code on the development PC's Intel PTT (E-146, PHYSICAL), the boots with the command lines of KI-60 (E-143,
VIRTUAL), and the missed blue screen with "View key 0" in the real MokManager (E-144, VIRTUAL). What it did not show stays here, each
with its level today:

- **What the independent tests of 2026-12-15 could not show without a VM** (UNIT or THEORETICAL until a record says VIRTUAL): "Esc
  twice" and "Continue, then No" with another certificate in the real MokManager, the wait with the real `plymouthd`, whether shim keeps an owner
  GUID chosen as a DER header (KI-47), the build checks on a base's real files in the image (`udevadm test`, `ujust check-anticheat`),
  the Logitech question of KI-26, the installer's page against Anaconda at other screen sizes, over RDP and in German, and a real full
  or read-only EFI partition (KI-51). Anaconda's error path with the clock section's new `%onerror` (KI-51, E-226,
  [record](../evidence/fixes/clock-onerror/README.md#what-the-lab-can-run-virtual)); *later:* seen in a VM, E-206 (VIRTUAL).
- **Genuine boot vectors of kernel 7.3.6** (KI-28): captured in the release run (E-144,
  [record](../evidence/M5/0.1.8/handoff-8c/README.md)). **Done on `dev` on 2026-12-15** (E-214,
  [record](../evidence/fixes/vectors-0.1.8/README.md)): they are `tests/vectors/tgos-0.1.8-protected` and `-general`, and the
  end-to-end verdict tests read them next to the 7.3.5 vectors.
- **One installation by hand from the 0.1.8 interactive ISO** next to a Windows-like disk, and one on an empty disk (step 8 (b) of the release run; *later:* the empty disk done in a lab VM, E-208, VIRTUAL, [record](../evidence/M5/0.1.8/iso-by-hand/README.md), where `bootc upgrade --check` says "Update available" for the running version (its diff: 0 layers added) and the first update receives 147 KB and stages nothing; next to Windows' partitions done too, the NTFS partitions and `EFI/Microsoft` unchanged, the fallback loader `EFI/Boot/bootx64.efi` now shim (KI-130); still open: a chip on Windows' local time when the installer starts, with [disk.sh](../evidence/fixes/real-pc/installer/tools/disk.sh), [rtc-watch.py](../evidence/fixes/real-pc/installer/tools/rtc-watch.py)).
- **On the real PC, at its first start of 0.1.8** (PHYSICAL once seen; task 3): `journalctl -b -u tgos-status` names the wait or nothing,
  there is no `CryptographyDeprecationWarning`, the dashboard says MET without "Refresh"; the event log of a start is 1,422 bytes longer
  with the key entry, so compare its size with the firmware's log area; on a PC with Windows installed from the 0.1.8 ISO, check
  `/root/tgos-ks-clock.log` and Windows' time ([physical-validation.md](physical-validation.md)). `sudo python3 -I
  tools/first-start-report.py` checks these at once, read-only, and writes a folder ready to commit (E-225, UNIT,
  [record](../evidence/fixes/first-start-report/README.md)); the dashboard and Windows' time stay checks by eye. *Later, 2026-12-16:* seen on
  the development PC (E-280, PHYSICAL, [record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md)): exit 0, every checked row PASS, the start's check `met` after waiting 0.11 s
  for `plymouthd`, no warning, the event log 52,528 bytes against a LAML of 65,536. Not checked: the dashboard by eye; this PC's
  Windows was not installed from the 0.1.8 ISO.
- **Suspend and resume on the real PC, with the monitor off** (by hand). The development PC's journal shows five
  suspends and resumes on 0.1.8 without an amdgpu or drm error (PHYSICAL, E-340, [record](../evidence/physical/journal-starts-0.1.8-2026-12-22.md)).
  It does not show whether the monitor was off, whether a picture came back, or what the AMD card's `power/control` read
  afterward. After a resume with the monitor off the screen must come back, and `power/control` must still read `on`. The
  rule of [D-055](decisions.md#d-055) is written for the card's runtime power-down; that it also covers the resume path
  through ATPX is THEORETICAL ([known-issues.md](known-issues.md), KI-80).
- **Independent review of what the release run changed.** The final reviews ran up to candidate 3
  ([second review](../evidence/fixes/real-pc/final-review-2/README.md)); the lows KI-91, KI-92 and KI-93 are fixed in 0.1.9 (E-212, E-172, E-171).
- The status part's report keeps six broken links (F5 of its independent test): the report is kept word for word.

### 3. The first change of version on a real PC — by hand

**Done for one PC on 2026-12-16** (E-280, PHYSICAL, one start, [record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md)): the development PC went from 0.1.7 to 0.1.8 and was
`met` all three ways below. The update was staged by hand with `rpm-ostree upgrade`, the daily update's path, not by the update's timer; the attestation's verifier ran on the same PC, as in E-064. The first real PC follows `stable` and has a local package, so it takes the
`rpm-ostree` path of the daily update (E-069).

`stable` moved to 0.1.8 on 2026-12-15 07:45 CST, and 0.1.8 was staged on the development PC the same morning by `sudo rpm-ostree
upgrade`, the path its daily update takes (E-148, PHYSICAL); it started on 2026-12-16 at 14:42 UTC. Done when the first real PC started a
new version and was `met` three ways:
the status check during the start (this also proves the PM-2 fix of 0.1.8 on real hardware), `sudo tgos status` after
the login, and an attestation by its real TPM. Recorded with PHYSICAL evidence. The first two, and the rest of task 2's list, are
in the report of `tools/first-start-report.py` (E-225); the attestation is not. The same report from the development PC before the
restart, with 0.1.7 running, is kept to compare with ([E-205](../evidence/fixes/first-start-report/baseline-0.1.7/README.md),
PHYSICAL): the two version rows NOT SEEN, and KI-01, KI-02, KI-80 and KI-04 as in 0.1.7.

### 4. Physical validation beyond one PC — by hand

Done when [physical-validation.md](physical-validation.md) steps 0 to 6 (and 8) passed on at least three machines that
together cover Intel PTT, an AMD fTPM, a discrete TPM, an AMD and an NVIDIA graphics card, with the verifier on a
second machine that trusts only physical anchors (step 4). Until then no PC is called "physically validated". Step 7
needs special equipment (a PCIe DMA test card) and a safety plan.

### 5. A whole match with an anti-cheat — by hand

**Done on 2026-12-15 for Fortnite** (E-122, [record](../evidence/physical/fortnite-2026-12-13-and-14.md)): the matches
of 2026-12-13 and 14 on the development PC, played by hand, TGOS 0.1.7 in Protected Gaming Mode, read afterward from the PC's logs;
two whole online matches were won in Easy Anti-Cheat sessions. Fortnite is the matrix's first `fully_verified` row
([matrix](game-compatibility-matrix.md)). What is left: other titles (the quickest is one full round of Goose Goose Duck,
E-065), and a match with `tgos status` run before and after, so that the verdict at match time is recorded too.

### 6. Reference values for the kernel and the initrd per release

Threat-model risk R10: the deployment is not pinned, and an exchanged initrd is not even detected. Done when each
release publishes reference digests for its kernel and initrd, the verifier can compare them, a test shows that an
exchanged initrd fails, and [threat-model.md](threat-model.md) R10 is updated.

**Done on 2026-12-15, released with 0.1.9 (E-211, [D-106](decisions.md#d-106), UNIT on VIRTUAL vectors):**
`data/reference/boot-files.json` lists the kernel and initrd of 0.1.6 to 0.1.8 for both images; check K-10 counts in the
verdict on TGOS protected boots; an exchanged initrd gives `not_met`, also through the real verifier
(`tests/test_boot_files.py`); the image build stops when its own files are not listed; R10 is updated. A
boot without `tgos.mode=protected` is `not_met` from the version after 0.1.10 on ([D-330](decisions.md#d-330)). What is left: the deployment and user space are not pinned (R10), K-10
has run on a physical PC once (E-282: `dev`'s agent and verifier on an installed 0.1.8, pass; a failing case on real hardware,
an installed 0.1.9 and an NVIDIA boot are not run), and the release steps must add each version (build-and-test.md, "Changing the base").

**Pinning the deployment ([D-115](decisions.md#d-115), accepted 2026-12-16):** TGOS builds its own initramfs, which
requires fs-verity on protected boots and measures the composefs digest into PCR 11. Built (E-258, UNIT) and released with 0.1.9; the lab
VM answered the [feasibility note](../research/deployment-pinning.md)'s five questions (E-231, VIRTUAL; question 2: one
`.ostree.cfs` digest per image, a fresh `bootc install-to-filesystem`, an ISO install and an updated VM alike). The release steps fill
`data/reference/deployments.json` with `tools/deployments.py` (E-259, UNIT); the release run's lab scripts record its `read` (E-284,
UNIT), which ran in two lab VMs (E-231 steps 8b and 9, VIRTUAL). The first start that runs the fs-verity migration waits for it and
ends `degraded` (E-231 steps 8b and 9); with the fix, E-263, the first start was usable in lab VMs (E-231 step 11, VIRTUAL: logins at 13 to 14 s,
no `bootc` timeout), but the migration's write-back still delayed one power-profile switch by 18.6 s. Since E-269 the walk syncs its
filesystem as it goes (UNIT, a btrfs stand-in: peak Dirty about six times lower, remounts about three times faster); in a lab VM the profile switches during the walk then took at most 2.07 s, and the walk about 1.9 times as long (VIRTUAL, one run; whether the pacing made the switches faster is not shown, [records](../evidence/fixes/verity-pacing/vm/README.md)); for the version after 0.1.9 it goes by inode and rests after each sync, and writes a sixth as much (VIRTUAL, [D-238](decisions.md#d-238)). Left:
listing the first release that way; a review of the repair for [KI-314](known-issues.md) by somebody who did not write it, then a lab run of the first release build with it, then `pins_deployment`; a physical protected start (in lab VMs a stopped start ended in the previous version after four counted starts, E-273's lab case,
[KI-151](known-issues.md), and a start that panics restarted after 30 s, E-265's, [D-130](decisions.md#d-130), both VIRTUAL); what a protected
start should do when the system's init is missing (a protected start now restarts and is counted, E-372, VIRTUAL, one run, [records](../evidence/fixes/init-restart/vm/README.md); General starts and 0.1.8 still stop at the shell, [KI-152](known-issues.md)); what a choice of 0.1.8 in the boot menu during a count should do (it makes 0.1.8 the default, E-273's
lab case, [D-135](decisions.md#d-135)); and the decision to count K-11 ([D-121](decisions.md#d-121)).
K-14, for the version after 0.1.10, shows how many local settings differ from the version's own ([D-335](decisions.md#d-335)). It rests on the same conditions, so it proves nothing before the rest of this list is done.

### 7. PCs with an incomplete firmware log

Review finding HW-1 and risk R13: some firmware logs cannot be replayed completely, and such PCs are `not_met` today.
Done when logs of real PCs have decided whether MB-1 may replay only PCRs 4, 7, 8, 9 and 14 and compare
`boot_aggregate` with the TPM's own PCRs 0 to 9, the decision is recorded in [decisions.md](decisions.md), and the
check and its tests follow it.

**Done on 2026-12-15, released with 0.1.9 (E-213, [D-107](decisions.md#d-107), UNIT):** the public logs answered
part of the question. The known PCR 5 case is a SHA-1 log that TGOS refuses anyway, twelve public SHA-256 logs and the
development PC's replay completely, and the policy now reads PCR 2 too. So MB-1 stays strict (Epic's requirement 4), but
a log that replays PCR 2, 4, 7, 8, 9 and 14 and whose seal holds against the TPM's own PCR 0 to 9 no longer hides the
other checks; MB-2 and K-1 stay unverified across such a gap. Local status and the remote verifier both follow it
(`tests/test_firmware_log_gap.py`). What is left: a SHA-256 log of a real PC that does not replay, and Epic's answer on
such PCs (KI-18).

### 8. Upstream proposals

Done when the two proposals are written and sent upstream: a lockdown gate for changing IOMMU domain types (risk R2),
and a measured event that says the IOMMU is active.

**Written (E-109, [D-097](decisions.md#d-097)), not sent:** three kernel patches as one RFC series (a fix for a crash that
the tests found in unpatched Linux, the lockdown gate, and the IMA record), tried in QEMU with an emulated Intel IOMMU
(VIRTUAL): [upstream/iommu-lockdown-and-measurement.md](upstream/iommu-lockdown-and-measurement.md). Sending is still
to be decided (table below): it needs the sender's name and sign-off.

**Faults that every Linux gamer can meet (2026-12-21; E-330 to E-333, [D-165](decisions.md#d-165)), not sent:** a fix
each for Mesa (the abort behind KI-82), KWin (fullscreen games at fractional scales, KI-190) and the kernel (Bluetooth
gamepads with short reports), tested without hardware: [upstream/README.md](upstream/README.md). Next for Mesa's: a run on the
development PC's Radeon with full memory; `bench/vramfull.py` fills the card for such a run
(E-442, E-444). The kernel's half of KI-82 is explained
by reading and in a user-mode kernel (E-441, E-443, E-447, E-448), and its trigger is removed in 0.1.9 ([D-206](decisions.md#d-206)). A full card
with tearing on was tried on the development PC ([D-207](decisions.md#d-207), E-446, PHYSICAL, [record](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md)): the refusal of KI-247 was seen once, in one of six turns. An
observation that seemed to speak against the explanation is cleared up by a reading of the raw trace on the PC ([readings](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); the trace is not published). Next for it: a test that reaches the refusal in most turns; a changed filler needs a review and a separate decision before
it runs there. A kernel patch for KI-247 is prepared (E-449, UNIT) and not sent. A fourth, for greenboot (KI-186, E-334), is tested without
a real restart. A second round (E-400 to E-402) adds a patch for
Xwayland (very fast, large monitors, KI-221) and a change for Mesa's Vulkan driver (a game that crashes at every start after full
graphics memory, KI-222), both tested without hardware. Next for the Mesa one, too: a run on the Radeon with full memory.

### 9. A newer Bazzite base for 0.1.10

0.1.9 keeps the base of 0.1.8 ([D-225](decisions.md#d-225)). Bazzite's stable of 2026-12-21 has kernel 7.3.9 and GRUB 2.12-84 with 16 security fixes.
**Urgent since 2026-12-22 (E-478):** 7.3.9 fixes CVE-2026-145930, with which any program becomes root ([KI-261](known-issues.md)). 0.1.9 closes the way to that module
([D-220](decisions.md#d-220)), but not on PCs whose network card needs it, and not the flaws in the kernel's built-in part.
0.1.10 did not wait for a newer base ([D-233](decisions.md#d-233)). **Done: 0.1.10 is the stable version since 2026-12-23** (E-509, E-496, E-497). It was done when:

- both new bases are compared with the old ones as for 0.1.8, and pinned in `lab/bases.sh` with their
  entries in `data/reference/boot-files.json` and `kernel-modules.json` ([Changing the base](build-and-test.md#changing-the-base)): **done** (E-479, [record](../evidence/M4/0.1.10/base/README.md));
- the new kernel's three tables exist ([D-127](decisions.md#d-127)): **done** (E-479, the sweep in VMs on GitHub's machines);
- the rest of the new base was read, and what it needs is in the build: **done** (E-500, [record](../evidence/M4/0.1.10/base/reviews.md); [D-230](decisions.md#d-230), [D-231](decisions.md#d-231));
- the wider list of modules that no program can bring into the kernel is in the image, and `tgos-closed-tls.conf` stays with the fixed kernel too ([D-221](decisions.md#d-221), E-480);
- a VM went from 0.1.9 to a build on the new base: GRUB 2.12-84 on the EFI partition after its first start, SB-5 passes at the next one, and K-10 passes (VIRTUAL).
- if the base has bootupd 0.4 by then: the lab case `an-old-boot-menu-and-the-2011-certificates` passes all its checks (KI-233), and the notes name KI-234.

### 10. The base after 0.1.10

0.1.10 has three costs that only a newer base takes away ([D-233](decisions.md#d-233)): a freeze at the start on some ASUS boards ([KI-276](known-issues.md)), flaws that Linux 7.3.10 fixes
([KI-278](known-issues.md)), and no driver for Fanatec wheels ([KI-277](known-issues.md); it also needs Terra's package repaired). The next base is the first stable Bazzite whose kernel has both the USB change taken back (`b8aedefa151e`) and the
fixes of 7.3.10. If it has the repair for AMD's built-in graphics too (`8125240b6d69`, [KI-280](known-issues.md)), so much the better. On 2026-12-23 Linux 7.3.11 came out with all three, and it repairs 549 of the 552 published flaws of 0.1.10's kernel (E-660, [record](../evidence/fixes/kernel-flaws-7.3.9/README.md)); no Bazzite has it yet. A program looks for it each day ([base-news.yml](../.github/workflows/base-news.yml), on `main` since 2026-12-23), and
`tools/new-base.py` makes the change in one step ([D-342](decisions.md#d-342), [how](build-and-test.md#changing-the-base)). The version after 0.1.10 waits for it a few days if it has to.
`dev` is built on Bazzite 45.20261228, which has the same kernel as 0.1.10 and Mesa 26.3.3 ([D-570](decisions.md#d-570), E-1105, [record](../evidence/fixes/base-45.20261228/README.md)). That is not the base this task waits for.
Done when such a base is pinned by the steps of task 9, or 0.1.10 already stands on one.

### 11. A protected layer under the kernel: wait, and look again

Not for 1.0. Linux has nothing like Windows' memory integrity on a normal PC, and TGOS waits for upstream instead of building it ([D-285](decisions.md#d-285), [D-286](decisions.md#d-286); the trials in VMs: [record](../evidence/kernel-layer/README.md)). Look again every few months, first in April 2027, whether one of the three
events of D-285 has happened. `kvm.git`'s `next` is the first place: the no-write and no-execute attributes for guest pages (branch `kvm-memprot-v4` in December 2026), whether they know a right to run for the kernel alone, and VM planes. Done when one has happened and a new record says what follows, or when the question is dropped.

### 12. Name `ryzen_smu` as withdrawn in K-12

Protected Gaming Mode refuses this driver in the version after 0.1.10 ([D-243](decisions.md#d-243)). Every PC with an older version loads it at each start, so K-12 must not name it before those PCs had time to update.
Done when, 30 days after that version is out, `tools/kernelmodules.py withdraw` has written the driver's digests of every listed kernel into `data/reference/kernel-modules.json`, with a test and an experiment row.

### 13. Hardening that waits for the version after 0.9

None of these is an open hole that is known. They make a flaw that somebody may find later lead less far, so 0.9 does not wait for them.

- Limits as `wpa_supplicant` and `avahi-daemon` get for 0.9, for other services of root that programs of the person may call: input-remapper's, `ratbagd`, and `nvidia-powerd` on the NVIDIA edition.
- A disk in an eSATA socket waits while the PC is locked, as USB devices, cards and Thunderbolt devices do ([D-273](decisions.md#d-273) to [D-276](decisions.md#d-276)).
- Names without a dot are not asked of the whole network by Samba's client either ([KI-315](known-issues.md)).
- The older interface of the kernel's packet filter is closed in Protected Gaming Mode, if nothing in the image needs it.
- `tgos status` says when the processor runs with old microcode.

Done when each is either in a version, with a record, or rejected in one.

### 14. Refuse the old GRUB, 30 days after 0.1.10 is stable

K-1 can refuse GRUB 2.12-81 and 2.12-83 from a day on ([D-332](decisions.md#d-332), [KI-372](known-issues.md)). 0.1.10 is the first stable version with GRUB 2.12-84, since
2026-12-23, so the day is **2027-01-22**. It is in the list on `dev` since then (`tools/refvalues.py grub-refuse --release 0.1.10 --stable-since 2026-12-23`), and the next version
carries it. **The notes of that version must name the day.**
To be decided for the same version: whether the kernels 7.3.5 and 7.3.6, which have the flaw of [KI-261](known-issues.md), are withdrawn from the lists too
([changing the base](build-and-test.md#changing-the-base), last paragraph). A withdrawn kernel gives `not_met` to every PC that has not updated.
Done when they do, a test start with GRUB 2.12-83 fails K-1 with the judge's day set after it, and SB-5 on a PC names the day before.

### 15. The TPM's own word about its key: on a real chip, and against the second flaw

For 0.9 the verifier asks the TPM to certify its attestation key ([D-365](decisions.md#d-365), [KI-405](known-issues.md)). It ran with a software TPM first, and on the development PC since 2026-12-25.

- **Done on 2026-12-25 with the pre-release `dev-ge6ac8ea`** (E-848, [record](../evidence/tpm-reference-code/README.md#on-a-real-chip-e-848)): both results say `certified`, and the answers took 2.26 and 2.22 s. [D-366](decisions.md#d-366)'s limit of 30 s stays for 0.9. What was asked for: `sudo tgos attest` twice on the development PC, with 0.9 and a verifier of 0.9. It makes no change in the TPM. Done when both signed results say `"attestation_key": {"proof": "certified"}`, and the verifier's
  `answer_seconds` (in `audit.jsonl`) are recorded. If they are far below 30, [D-366](decisions.md#d-366)'s limit can go down. If the TPM does not do one of the steps, `stable` waits.
- **After 0.9:** if the measured time is long enough to disturb a game, a verifier can remember that an attestation key was certified, so that `tgos session` ([D-350](decisions.md#d-350)) does it once and not for each question.
- **After 0.9:** an elliptic-curve endorsement key against CVE-2026-6727, without giving one TPM two names ([D-123](decisions.md#d-123)). Done when a decision record says how, or why not.

### 16. Intel PCs whose firmware lets a card send its own addresses

On an Intel PC whose firmware lists its slots for ATS, a card can send ready-made addresses past the IOMMU ([KI-374](known-issues.md), [D-333](decisions.md#d-333)). The firmware's table DMAR says which PCs these are.
After 0.9: let the initrd write into its record whether the table lists slots (ATSR), so that IO-1 can tell the PCs apart; then find out what those PCs can do, for example `pci=noats` where no device inside the processor needs ATS (SATC).
Look also whether Linux has the repair for `pci=noats` on such PCs. Done when IO-1 fails or passes such a PC for a stated reason, seen on a real one.

### 17. Games that Heroic starts

TGOS says why a game closed only for games of Steam and Epic's launcher ([KI-305](known-issues.md)). [What the other launchers write down](../evidence/why-game-quit/other-launchers.md) was read for 0.9. Heroic keeps a log for each game, without an exit code. It waits for the version after 0.9, because nobody has
seen a real log of it, and a wrong guess would blame an anti-cheat. In this order: real logs from a VM; Heroic in `tgos why` on request, without a notice; then notices for what was written down only, after an independent review.
Done when `tgos why` names a Heroic game with the right start and end in a VM, for a normal end, the Stop button, a crash and a refused start, and blames no anti-cheat in any of them; or when a record says why not.

### 18. Console mode on a real television

An optional full-screen interface for a television and a controller, with the look of the desktop, is part of 0.9 ([console-mode.md](console-mode.md), [D-450](decisions.md#d-450) to [D-454](decisions.md#d-454)). What is left needs a real PC: [seventeen short steps](console-mode.md#what-only-a-real-pc-can-answer) with a controller, a television and real
launchers. Step 5 decides whether the menu over a game stays as it is ([KI-525](known-issues.md)). After that, in this order: the lock and the sign-in with a controller, and a pointer on the stick for windows of other programs. Done when each step has its answer in a record.

### 19. The graphics path: measure before anything changes

[docs/graphics-stack.md](graphics-stack.md) ranks what was read between a game and the screen (E-1106; THEORETICAL, a few lines measured in a container without a graphics card). No game was started for it, so nothing in it explains uneven frames on a PC yet. What is left, in this order:
the rows under [To measure before anything changes](graphics-stack.md#to-measure-before-anything-changes), each with the measurement it names, most of them on a PC with a real graphics card, and no setting changes before its row is measured ([how](game-performance-measurement.md));
the rows that are open without a row in [docs/known-issues.md](known-issues.md), the Xwayland release candidate and the updater's check for a busy processor, each of which gets one with its own change; and a base with the kernel build 7.3.9-ogc2.1 or later, whose step is [KI-725](known-issues.md)
and which takes the driver's private color properties away from Radeon hardware before DCN 3.0 ([KI-720](known-issues.md)). KWin 6.8.5 comes with a base; its changes for frame timing are read again then.
Done when each row of that table has a kept measurement or a written reason why it was dropped, and every finding of the page that is open has its row in docs/known-issues.md.

## What version 0.9 needs, and what is left for 1.0

0.9 is the version after 0.1.10. A list of about 145 edge cases and ten release criteria was set on 2026-12-22 for 1.0, and divided on 2026-12-23
([D-199](decisions.md#d-199)): everything that the project can test by itself is required for 0.9, and what needs real graphics cards, games, accounts or more PCs stays for 1.0.
Each half has a page of its own with the state of each case: [release-criteria-0.9.md](release-criteria-0.9.md) and [release-criteria-1.0.md](release-criteria-1.0.md).

What 0.9 still needs is in one table there, [What is left](release-criteria-0.9.md#what-is-left). In order:

1. the one case that is left, seven days without a restart, which runs on GitHub's machines until about 2026-12-30 ([how](build-and-test.md#the-lab-on-githubs-machines)); no case
   asks for a change to TGOS anymore (since 2026-12-24);
2. the freeze, one pass of everything on the version itself, and the release. [When testing ends](release-criteria-0.9.md#when-testing-ends) says how much is tested then, and which
   faults hold the release;
3. *done with a pre-release (E-848):* two attestations on the development PC, which show the TPM's new proof on a real chip (task 15);
4. before `stable` moves to 0.9: an independent review of the security of the new pages for signing in and for the lock ([D-510](decisions.md#d-510)). Everything else about them was reviewed. Done when somebody who did not write them has looked at
   what happens to a typed password and whether the lock can be passed, and what was found is repaired.

Done when: every case of 0.9's page says **shown**, its release criteria hold on the version that is released (the seven days without a restart are not repeated on it), and the notes name what only 1.0 can show.

## Housekeeping

- Bring `dev` (and `next`) up to `main` after the release of 0.1.8 is merged.
- Delete the `wip/` branches that were merged (`wip/0.1.8`).
- Remove the files that the work on 0.1.8 left in the lab ([status.md](status.md#the-lab)), after a separate decision.

## What has to be done by hand

Decisions still to be made, and actions only the maintainer can take. None of them blocks task 1, except root on the development PC.

| What | Why it matters | Where it is described |
|---|---|---|
| Start the lab after a restart of the development PC (root) | Automated work has no root; the lab is down after every restart | [status.md](status.md#the-lab) |
| Run the restart tests on the real PC (task 1) | Only the maintainer can restart that PC | [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md) |
| Record a whole match of more titles: Goose Goose Duck, Enlisted (task 5; Fortnite is done, E-122); and run `sudo tgos status` before and after the next one | Needs accounts and a person | [games record](../evidence/physical/games-2026-12-11.md) |
| Make the new update keys on two USB sticks: `python3 -I tools/update-keys.py make`, about ten minutes, before the next version is frozen. With one stick: `make --one-stick`, and a cloud drive for the second copy ([D-361](decisions.md#d-361)). Nothing is deleted | A stolen key is a stolen update channel (threat-model R8). Without this step the next version ships the old keys, and the gap stays | [update-keys.md](update-keys.md#once-make-the-keys), KI-13 |
| When the new keys are in the newest developer builds (0.1.10 is on `stable` since 2026-12-23, as it has to be): `update-keys.py finish` from the working stick. It checks both copies and then deletes GitHub's old key. Then delete the old folder on the PC | Until then whoever has a push token can read the main key | [update-keys.md](update-keys.md#once-when-the-developer-builds-have-the-new-keys-take-the-old-key-off-github-and-off-the-pc), KI-14 |
| Sign each later version from the working stick | GitHub cannot do it anymore ([D-360](decisions.md#d-360)) | [update-keys.md](update-keys.md#at-every-release-sign-it) |
| Fedora's and Bazzite's names and logos in the image | The words are settled for version 0.9 ([D-420](decisions.md#d-420)). Open: the logos and pictures, with TGOS's own look, and the names that the start measures ([KI-480](known-issues.md)) | [known-issues.md](known-issues.md#open-decisions), KI-16 |
| Whether to file the reports and fixes for other projects, and from which account | Drafts, not filed: two fixes for Mesa and one for KWin, whose text must be written by a person, by hand (their rules forbid text by an AI); a kernel patch for Bluetooth gamepads, which needs a sign-off; a patch for greenboot and one for Xwayland, which need a sign-off; comments on Xwayland and drm/amd issues for KI-80 and KI-82; a report to the board maker. Filing needs accounts | [upstream/README.md](upstream/README.md), E-126, E-330 to E-332, E-334, E-400, E-401 |
| Whether to send the three kernel patches of task 8, under the sender's own name | Only the sender may add the `Signed-off-by` that certifies the patches, and must be able to answer the maintainers' questions; sending puts the name and address on public lists | [upstream/iommu-lockdown-and-measurement.md](upstream/iommu-lockdown-and-measurement.md), E-109 |
| Whether to send the kernel patch for refused tearing flips on a full Radeon (KI-247), under the sender's own name | Only the sender may add the `Signed-off-by`, and must be able to answer the maintainers' questions; sending puts the name and address on public lists. Not ready: the patch is tested with KUnit only. The refusal was seen once on a card with the unpatched driver (E-446), and there is no reliable way to repeat it yet. The observation that seemed to speak against the explanation is cleared up ([readings](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md), read on the PC from traces that are not published). Still missing: the unpatched and the patched driver compared on a card, and which condition in the driver refused | [upstream/amdgpu-async-flip-full-card.md](upstream/amdgpu-async-flip-full-card.md), E-446, E-449 |
| Whether to send the vendor submission | Draft, not sent | [vendor-submission.md](vendor-submission.md), KI-17 |
| Confirm that K-6 counts `virtio_mmio.device` | Chosen in the kernel work for 0.1.8; not confirmed yet | [E-071](../DEVELOPMENT.md), [kernel record](../evidence/fixes/real-pc/kernel/README.md) |
| Confirm that `/dev/uhid` belongs to root only and that `quiet rhgb` stays; confirm that Universal Blue's backup key is not accepted, so that a change of their key stops the build until a person changes `lab/ublue-os.pub` and its hash | Done in 0.1.8; `logi-ffb` then works only as root | [known-issues.md](known-issues.md), KI-25, KI-26 |
| Keep the status helper's wait while systemd still starts the system (after 180 s of uptime) and PM-2's count of zombies? | The plan for 0.1.8 did not ask for either | [known-issues.md](known-issues.md), KI-01 |
| The installer's page: ask for the key check ("View key 0"), and say the page in more than English? For the next release, change KI-50 too (write nothing into the chip when its time is within 60 s of the network time)? KI-52 and KI-51 are fixed in 0.1.9 (E-174, E-226) | All are code under `image/installer/` that only an Anaconda VM can test | [known-issues.md](known-issues.md), KI-04, KI-50 to KI-52 |
| Keep the words of the key check, which a VM has shown since (E-144, E-451); keep the exit code 1 of `tgos bootentries status` for a missing or different key file | Chosen in the work on the boot menu | [known-issues.md](known-issues.md), KI-04, KI-46 |
| Search every text file in `rollback-check.py` (KI-48), and accept a likely false stop of the stricter udev check at a new base | False stops on a whole image are unknown | [known-issues.md](known-issues.md), KI-48, KI-49 |
| `docker.io/library/registry:2` from Docker Hub in two lab scripts: acceptable or another source? | A supply-chain question for the lab | [known-issues.md](known-issues.md), KI-27 |
| Whether TGOS's own hardening should count in the verdict | Today it is reported, not counted ([D-017](decisions.md#d-017)) | [known-issues.md](known-issues.md#open-decisions), KI-19 |
| Whether to rewrite the public history to remove personal data (E-061) | Changes every commit id that installed systems and records name | [known-issues.md](known-issues.md#open-decisions), KI-15 |
| Whether to change the working defaults of the everyday-annoyances work: no SELinux module for old Source engine games, and keeping the `game-performance` stand-in, Wi-Fi power saving off, the hostname mode and the 2 GiB core cut | They are recommendations, set as working defaults and still to be confirmed | [D-090](decisions.md#d-090), [D-091](decisions.md#d-091), KI-120 |
