# Documentation pass for TGOS 0.1.2: lead brief (2026-12-08)

The code is frozen for 0.1.2. The documents still describe, in places, the state before review rounds 3, 4, 4b and 4c. This pass
brings every document up to the code and the evidence, and an independent auditor then checks the result claim by claim.

## Who edits what

| Writer | Files (nobody else edits them) |
|---|---|
| security | `docs/threat-model.md`, `docs/attestation-protocol.md` |
| matrix | `docs/requirements-matrix.md`, `docs/architecture.md`, `docs/physical-validation.md` |
| user | `docs/protected-gaming-mode.md`, `docs/install-and-recovery.md`, `README.md` |
| vendor | `docs/vendor-submission.md`, `docs/performance.md`, `docs/game-compatibility-matrix.md`, `docs/research-report.md` |

The lead owns `DEVELOPMENT.md` and `docs/final-report.md`.

**Do not edit anything else.** The code is frozen for 0.1.2, and the released images contain `src/`, `data/`, `image/` and `packaging/` exactly
as they are now. If one of those files says something wrong (for example
`image/README.md`), report it as an open point. Do not start, stop or connect to lab VMs, the registry or the verifier on port 8080,
and run nothing heavy in the lab: it has 8 GB for everything. Reading files and short offline commands are fine.

## Where the proposed changes are

1. `evidence/fixes/round3/doc-changes-proposed.md` (37 changes).
2. The sections "Proposed doc changes" in `evidence/fixes/round4/review-summary.md`, `evidence/fixes/round4b/review-summary.md` and
   `evidence/fixes/round4c/review-summary.md`. Also read their "Not closed / notes" and "Known limits", which often belong in a document.
3. The lead patch and the parameter sweep after round 4c: DEVELOPMENT.md E-044 and `evidence/fixes/round4c/lead/`.

Treat them as proposals written at that moment. Later rounds changed some of the behaviour. **The current code decides**
(`src/tgos`, `image/`, `data/`), then the evidence. Where a proposal says "D-008" for the verdict, the decision is now **D-009**.
Skip a change that is already in the document, and one that the code no longer supports; say so in your result.

## Facts that must come out right everywhere

- **Verdict (D-009).** `eac_linux_v2_platform_requirements` counts Epic's 12 published checks (TPM-1, MB-1, MB-2, SB-1..3, K-1..5, IO-1), **K-6**
  (measured command line) and, on TGOS protected boots only, **PM-2** (runtime enforcement). Unknown or missing means `not_met`. The list
  is `VERDICT_CHECKS` in `src/tgos/policy/checks.py`.
- **K-6** is a reject list, read with each parameter's own parser. It is not an allowlist: a word that TGOS has not reviewed passes. Since
  0.1.2 it rests on three completeness checks: the early words read from the kernel's machine code, the user-space keys read from
  the image's programs, and the parameter sweep (E-044: every name in the kernel's parameter tables booted once on emulated VT-d
  and AMD-Vi). Name the limits too: one word per boot, no EFI and no TPM in the sweep, virtual hardware. Do not copy the whole word list
  into a document. Point to the code and give a few examples per group.
- **PM-2 remotely** rests on facts the attester reports. They can add a failure, never prove enforcement. A remote verifier never
  sees a masked unit in `/etc`, and a lying attester can report "ok".
- **Honest configurations that fail on purpose** belong in the user documents: `mitigations=off`, `nokaslr`, `init_on_alloc=0`, `memmap=`
  workarounds, `intel_iommu=off`, `iommu=pt` and similar. `tgos status` names the word and the command that removes it.
- **Known limits, documented and not fixed:**
  - the development verifier keeps every appraised evidence body on disk, has no CPU limit per client address, and two client
    addresses together can occupy all its connection slots;
  - the deployment is not pinned: `ostree=`, `roothash=`, `usrhash=` and `systemd.verity_*` are not judged, and neither the initrd nor the
    kernel digest is compared with a reference (an older kernel that is validly signed is accepted: BYOVK, R10);
  - a GRUB build that is missing from the reference list fails MB-2 and K-1 until it is listed (FF3-1);
  - shim's fallback path after the firmware lost its boot entries can fail one boot.
- **Everything measured so far is VIRTUAL** (QEMU/KVM, OVMF Secure Boot, swtpm, emulated IOMMU), except the Intel PTT EK chain (E-015). No physical
  PC has run TGOS. No vendor has accepted TGOS. The vendor submission is a draft that has not been sent.
- **No game is "supported" because it starts.** Keep the categories of `data/games/games.yaml`.

## Results of 0.1.2

**Known (E-045, VIRTUAL, 2026-12-08):** both images are built, the desktop image is bit-identical when rebuilt, and the whole release test passed
on the lab VM: signed update 0.1.1 to 0.1.2, rollback and roll-forward (each boot attested `met_on_virtual_tpm`), unsigned and foreign-signed
images refused, runtime enforcement, security suite (30 of 30 executable tests; the other 5 need physical hardware), leaving TGOS for stock
Bazzite without leftovers, NVIDIA-open image without a GPU. 1,372 unit tests pass, 1 is skipped. The benchmarks in `docs/performance.md` were
measured on 0.1.1 (E-040) and were not repeated.

**ISOs (E-046, VIRTUAL, 2026-12-08):** the 0.1.2 installer ISO is built (6.19 GB, SHA-256 in `evidence/M4/0.1.2/iso/artifacts.txt`), all RPMs of the
installer environment are verified against the Fedora 45 key, and an unattended installation from the lab ISO onto an empty disk, including the
real MokManager confirmation of the Universal Blue key, ended in Protected Gaming Mode with `met_on_virtual_tpm` locally and remotely. Not
tested: the interactive installer's own screens, and a physical PC. There is no public registry: an installed system's update source is the
lab name `localhost/tgos:0.1.2`.

## Style

- The reader does not know the review rounds. Explain the fact first; a review ID (D4BP-1, FF3-2) may follow in brackets in the threat
  model and the requirements matrix, and nowhere else.
- Short, plain sentences. Say what happens and what the reader can do. No marketing, no filler, no "comprehensive".
- Keep the structure of each document and its headings, unless a section is wrong as a whole. Do not let a document grow without need:
  replace outdated text instead of adding a note beneath it.
- Wrap text at about 120 characters. Table rows stay on one line. Relative links must point to files that exist.
- `[VERIFIED]`, `[MITIGATED]`, `[PARTIAL]` and `[OPEN]` labels must match the evidence. Do not upgrade one without new evidence.
