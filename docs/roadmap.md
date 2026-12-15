# TGOS roadmap

**As of 2026-12-14.** This is the list of what comes next, in order of priority. Each task says when it is done. A task
is done only when its acceptance criteria hold and the evidence is linked (see [CLAUDE.md](../CLAUDE.md)). When a task is
done, record it in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, update [status.md](status.md), and remove the task
here or move the next one up. Open problems without a task yet are in [known-issues.md](known-issues.md). Made
decisions are in [decisions.md](decisions.md).

Tasks marked **owner** cannot be finished without the project's owner: root on the development PC, the real hardware,
a game account, a signing key, or a decision that is theirs.

## Next tasks, in order

### 1. Finish the restart tests and run them on the real PC (E-070) — owner for the last step

The tests of [physical-validation.md](physical-validation.md) that need a restart have not been run on any real PC.
A tool that runs them all as one command is written but unfinished, on `dev` since 2026-12-15 (`lab/suite/physical_restarts.py`;
the safety review's findings are changed in code, UNIT, E-175). [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md) says
what is left and how to rehearse it in the lab.

Done when:
- every finding of the three reviews is applied or answered in the hand-off file, and an independent reviewer who did not
  write the fixes has read the final diff;
- the final version passed a whole series in a lab VM, and a series with one change left out failed where it should
  (VIRTUAL, evidence linked);
- every bad case of `lab/suite/provoke_restarts.py` ran, and afterwards `/etc`, `/boot`, the GRUB environment and
  `/var/lib/tgos` were as before, apart from the results the tool writes (VIRTUAL, evidence linked);
- `lab/suite/physical.py` (the tests without a restart) ran again on the real PC after its refactoring, with no restart
  and with the results of E-067 or an explanation of each difference (PHYSICAL);
- the work has reached `main` (it is on `dev` since 2026-12-15), and the hand-off file is deleted with the E-070 record;
- **owner:** the owner ran the series on the real PC, and the results are recorded as E-070 (PHYSICAL).

### 2. Finish version 0.1.8 and release it — owner for root on the development PC

0.1.8 fixes the faults the first real PC showed and moves to the newer Bazzite base (45.20261207, kernel
7.3.6-ogc4.1). It also fixes a critical fault of 0.1.5 to 0.1.7 in how enrolled keys are read
([known-issues.md](known-issues.md), KI-47). The work is on `dev` since 2026-12-15 (one pull request per part, PRs 8 to 14). On 2026-12-15 independent provers
checked four of its parts without a VM (UNIT), their findings were fixed or listed as known issues, the parts' needs were
applied, and the experiments were recorded as E-071 to E-079 ([status.md](status.md#work-in-progress)). What is left needs
the lab and then the owner: the lab's unit tests, the release run with what the provers could not show
without a VM, the update with a layered package, a final review, the tag. `HANDOFF-0.1.8.md` there gives the state of each
part and the remaining steps in detail. Its section 7 lists the decisions for the owner that the 2026-12-15 work raised,
among them whether the description of KI-47 may go public, with the push to `dev`, before a release fixes it. The same
holds for the audit's findings, which are public in the repository as soon as it is pushed (KI-60 to KI-69). The audit's
fixes (E-090 to E-095, UNIT) are or will be on `dev`: four independent reviewers have tried to break them and the second
rounds fixed what they found (E-095); the lab's release run must show what they could not (a VM boot with the command lines of KI-60; a PHYSICAL re-check of the EK rules on the development PC, KI-62).

Done when:
- each of the five parts (kernel, menu, status, base, installer) has an independent prover's report that found no
  unresolved fault, and the installer part is finished and shown in a VM (VIRTUAL);
- each part's open needs (document texts, lab checks, release-test steps) are applied, and the experiments are recorded
  as E-071 onwards;
- all unit tests pass in the lab, and every new test was shown to fail on the code of 0.1.7;
- `dev` was brought up to `main`, the work was pushed to `dev`, and GitHub's developer build of both images succeeded;
- the release run (`lab/release-all.sh`) passed every stage, including a missed MOK screen on purpose and the new boot-menu
  entry, and what the provers could only read or test without a VM is shown in one (`HANDOFF-0.1.8.md`, step 8 (d)), and
  `release/tested-images.json` holds the new digests;
- a 0.1.7 VM with a locally layered package (like the real PC) found 0.1.8 through its daily update and was
  `met_on_virtual_tpm` afterwards (VIRTUAL);
- the tag `v0.1.8` is pushed, GitHub's build had the tested digests and signed them, and `stable` was moved by hand
  after the check that the workflow does;
- the documents describe 0.1.8, and `HANDOFF-0.1.8.md` is deleted before the merge into `main`.

### 3. The first change of version on a real PC — owner

No real PC has changed version yet. The first real PC follows `stable` and has a local package, so it takes the
`rpm-ostree` path of the daily update (E-069).

Done when, after `stable` moved to 0.1.8, the first real PC loaded 0.1.8 by itself, started it, and was `met` three ways:
the status check during the start (this also proves the PM-2 fix of 0.1.8 on real hardware), `sudo tgos status` after
the login, and an attestation by its real TPM. Recorded with PHYSICAL evidence.

### 4. Physical validation beyond one PC — owner

Done when [physical-validation.md](physical-validation.md) steps 0 to 6 (and 8) passed on at least three machines that
together cover Intel PTT, an AMD fTPM, a discrete TPM, an AMD and an NVIDIA graphics card, with the verifier on a
second machine that trusts only physical anchors (step 4). Until then no PC is called "physically validated". Step 7
needs special equipment (a PCIe DMA test card) and a safety plan.

### 5. A whole match with an anti-cheat — owner

**Done on 2026-12-15 for Fortnite** (E-122, [record](../evidence/physical/fortnite-2026-12-13-and-14.md)): the owner's
matches of 2026-12-13 and 14 on the development PC, TGOS 0.1.7 in Protected Gaming Mode, read afterwards from the PC's logs;
two whole online matches were won in Easy Anti-Cheat sessions. Fortnite is the matrix's first `fully_verified` row
([matrix](game-compatibility-matrix.md)). What is left: other titles (the quickest is one full round of Goose Goose Duck,
E-065), and a match with `tgos status` run before and after, so that the verdict at match time is recorded too.

### 6. Reference values for the kernel and the initrd per release

Threat-model risk R10: the deployment is not pinned, and an exchanged initrd is not even detected. Done when each
release publishes reference digests for its kernel and initrd, the verifier can compare them, a test shows that an
exchanged initrd fails, and [threat-model.md](threat-model.md) R10 is updated.

### 7. PCs with an incomplete firmware log

Review finding HW-1 and risk R13: some firmware logs cannot be replayed completely, and such PCs are `not_met` today.
Done when logs of real PCs have decided whether MB-1 may replay only PCRs 4, 7, 8, 9 and 14 and compare
`boot_aggregate` with the TPM's own PCRs 0 to 9, the decision is recorded in [decisions.md](decisions.md), and the
check and its tests follow it.

### 8. Upstream proposals

Done when the two proposals are written and sent upstream: a lockdown gate for changing IOMMU domain types (risk R2),
and a measured event that says the IOMMU is active.

**Written (E-109, [D-097](decisions.md#d-097)), not sent:** three kernel patches as one RFC series (a fix for a crash that
the tests found in unpatched Linux, the lockdown gate, and the IMA record), tried in QEMU with an emulated Intel IOMMU
(VIRTUAL): [upstream/iommu-lockdown-and-measurement.md](upstream/iommu-lockdown-and-measurement.md). Sending is the
owner's (table below): it needs the sender's name and sign-off.

## Housekeeping

- Bring `dev` (and `next`) up to `main`. This is part of task 2, before its first push to `dev`.
- After task 2, delete the `wip/` branches that were merged.
- Remove the lab files that the lead session left on the development PC ([status.md](status.md#the-lab) lists them),
  after asking the owner.

## Waiting for the owner

Decisions and actions only the owner can take. None of them blocks tasks 1 and 2, except root on the development PC.

| What | Why it matters | Where it is described |
|---|---|---|
| Start the lab after a restart of the development PC (root) | Agents have no root; the lab is down after every restart | [status.md](status.md#the-lab) |
| Run the restart tests on the real PC (task 1) | Only the owner can restart that PC | [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md) |
| Record a whole match of more titles: Goose Goose Duck, Enlisted (task 5; Fortnite is done, E-122); and run `sudo tgos status` before and after the next one | Needs accounts and a person | [games record](../evidence/physical/games-2026-12-11.md) |
| Move the spare update-signing key offline, and both private keys off the development PC | A stolen key is a stolen update channel (threat-model R8) | [known-issues.md](known-issues.md#security-residual-risks), KI-13 |
| How to protect the signing key on GitHub (for example an environment with a required reviewer) | A push to `dev` runs code from the pushed commit with the key | [known-issues.md](known-issues.md#security-residual-risks), KI-14 |
| A licence for the repository | The repository has none; needed before the vendor submission | [known-issues.md](known-issues.md#open-decisions), KI-16 |
| After the update to the first version with the display-wake rule: remove the local workaround with `sudo rpm-ostree kargs --delete=amdgpu.runpm=0`, restart, and let the monitor sleep once | The only test of the rule at a real start (`journalctl -k -t tgos-gpu-runtime-pm` must say "switched off"); the workaround would hide a fault of the rule | [known-issues.md](known-issues.md), KI-80; [record](../evidence/fixes/real-pc/display-wake/README.md) |
| Fedora's and Bazzite's names and logos in the image | Must be settled before TGOS is given to other people | [known-issues.md](known-issues.md#open-decisions), KI-16 |
| Whether to file the reports for other projects, and from which account | Drafts, not filed: comments on Mesa, Xwayland and drm/amd issues for KI-80 and KI-82, and a report to the board maker; filing needs accounts | [upstream/README.md](upstream/README.md), E-126 |
| Whether to send the three kernel patches of task 8, under your name | Only the sender may add the `Signed-off-by` that certifies the patches, and must be able to answer the maintainers' questions; sending puts the name and address on public lists | [upstream/iommu-lockdown-and-measurement.md](upstream/iommu-lockdown-and-measurement.md), E-109 |
| Whether to send the vendor submission | Draft, not sent | [vendor-submission.md](vendor-submission.md), KI-17 |
| A longer time limit for `/boot` to appear on very slow disks | Raised by the 0.1.8 work | [known-issues.md](known-issues.md#defects-in-tgos), KI-22 |
| Whether TGOS's own hardening should count in the verdict | Today it is reported, not counted ([D-017](decisions.md#d-017)) | [known-issues.md](known-issues.md#open-decisions), KI-19 |
| Whether to rewrite the public history to remove personal data (E-061) | Changes every commit id that installed systems and records name | [known-issues.md](known-issues.md#open-decisions), KI-15 |
