# Audit part B: measured-boot policy (dev cd9ac0a)

Commit: `cd9ac0a2c034e32b0b4fbfb67aef59aff0bf626c` (branch `dev`), read-only worktree. Nothing in the worktree was changed.
Level: UNIT only. Everything was run as Python unit tests in a container, against the genuine 0.1.8 lab vector
`tests/vectors/tgos-0.1.8-protected` and the real `data/reference/boot-files.json` (`tests/conftest.py` is not loaded by
the proof tests, so the test-only Fedora entry plays no part). No GRUB, kernel, shim, firmware or TPM was run. Every
statement below about what GRUB or the kernel does is **THEORETICAL** (read from memory of their sources, not run).

Proof tests: `/tmp/audit3-B/proof-tests/` (`_common.py`, `test_k10_newc_initrd.py`, `test_k10_dash_initrd.py`).
Run: `cd /tmp/wt-audit3 && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider /tmp/audit3-B/proof-tests/`
Result on cd9ac0a: `4 failed, 4 passed in 0.48s` (the 4 failures are the findings, the 4 passes are controls).

## Findings

| Id | Severity | File:line | What | How the test shows it | Suggested fix |
|---|---|---|---|---|---|
| B-1 | high (gives `met`, so critical by the scale's letter; THEORETICAL on GRUB and kernel behaviour; see note) | `src/tgos/policy/measured.py:753-766` (`_initrd_files`, the `newc:` branch at 763-764); `src/tgos/policy/bootfiles.py:264` (count rule); `src/tgos/policy/checks.py:736` (`boot_files_check`) | K-10 accepts the published initrd when GRUB is told `initrd newc:NAME:<published initrd>`. GRUB still opens and measures the file (PCR 9 holds exactly the genuine digests), and `_initrd_files` strips `newc:NAME:` and counts one file, so the RB-5 count rule passes. But GRUB hands the kernel a cpio archive that holds one regular file `NAME` whose content is the still-compressed published initramfs: its `/init` never runs, and the kernel mounts `root=` itself (THEORETICAL). K-10 then says "the kernel and initrd of tgos 0.1.8" for a boot on which no code of that initrd ran. This also breaks K-11's premise (D-121: "K-10 matched an initrd that measures the deployment from the start"): with a `pins_deployment` entry, a PID 1 of the owner's choice can extend the whole expected PCR 11 sequence itself and K-11 passes. | `test_k10_newc_initrd.py`: `test_newc_wrapped_published_initrd_must_not_pass_k10` (local `evaluate`: K-10 `pass`, verdict `met`); `test_newc_wrapped_published_initrd_through_the_real_verifier` (real `Verifier`, SimTPM, sealed log, virtual anchor: K-10 `pass`, `met_on_virtual_tpm`); `test_k11_must_not_pass_when_the_pinning_initrd_was_only_wrapped_as_a_file` (K-11 `pass`). Controls pass: the genuine 0.1.8 boot is `met`; a second initrd file fails K-10; K-11 passes on the genuine sequence. A scratch run also gave `met` with `root=UUID=` replaced by `root=PARTUUID=... rootfstype=btrfs` and `ostree=` removed (K-6 pass), i.e. a command line the kernel could mount without an initramfs (THEORETICAL). | In `_initrd_files`, do not unwrap `newc:`: count a `newc:` component as "not given to the kernel as an initramfs" and make K-10 fail (for example return a marker that `boot_files_finding` reports as a problem). TGOS's own BLS entries never use `newc:`, so failing closed costs nothing. Add a test that fails on cd9ac0a (the proof test above can be reused). |
| B-2 | high (gives `met`; THEORETICAL on GRUB behaviour, same note as B-1) | `src/tgos/policy/measured.py:762` (`if a and not a.startswith("-")`) | `_initrd_files` drops every `initrd` argument that starts with `-`, as if GRUB's `initrd` took options. GRUB's `initrd` (`grub_initrd_init`) takes no options and opens every argument as a file, in order (THEORETICAL; Fedora's patched GRUB not checked). With `initrd <published initrd> -x` GRUB opens and measures the published initrd, fails to open `-x`, and the command fails; GRUB then boots the kernel with no initrd (the familiar "file not found, press any key" followed by a boot without initramfs). PCR 9 holds exactly the genuine digests, the policy counts one file, and K-10 passes. Same consequence as B-1, another spelling. The `-` filter has been in the code since 0.1.5 (commit 5a10286) but became security-relevant with K-10's count rule. | `test_k10_dash_initrd.py`: `test_dash_argument_after_the_published_initrd_must_not_pass_k10` (K-10 `pass`, verdict `met`). Control passes: a second plain path is counted (2 != 1) and fails K-10. | Count every argument after `initrd` as a file (drop the `-` filter), or fail K-10 when any argument is not a plain path. Better still, for K-10 accept only the exact shape TGOS writes: one `initrd` command with exactly the published number of plain path arguments. |

Note on severity for B-1 and B-2: by the given scale a false `met` is critical. They are rated high here because (1)
they rest on GRUB and kernel behaviour that was not run, and (2) what they gain today, running a root file system of the
owner's choice, overlaps the open deployment gap (R10: `ostree=`/`root=` are not judged, and no released entry has
`pins_deployment`). They become the direct way round K-11 and D-115 once an entry pins the deployment. If the lab
confirms GRUB's behaviour, rate both critical.

## Checked and sound

All UNIT, against cd9ac0a.

- PCR 7 relabelling: changing the event type of EV_EFI_ACTION "DMA Protection Disabled" (or other PCR 7 events) only
  moves the event into the unexplained or unbound lists; no relabel turns a PCR 7 fact into a pass.
- EV_NO_ACTION additions are read as no facts. Only `StartupLocality` changes replay (PCR 0 start value), and a forged
  locality cannot reproduce the real PCR 0.
- Cross-PCR ordering: every ordering comparison in `measured.interpret`, K-10 and K-1 compares events of the same PCR
  (PCR 4 with PCR 4, PCR 7 with PCR 7, PCR 9 with PCR 9). Moving events between PCRs in the log is not a lever.
- D-107 gap path: when the firmware log has a gap, MB-1 fails and MB-2 and K-1 are forced to UNKNOWN, so the verdict is
  never `met`. The seal on that path uses the alternative PCR values only when the quote over them verifies.
- IMA template name: relabelling the boot_aggregate template (for example to an sha1-only template) gives SEAL_MISSING,
  not a pass.
- `named()` and the KI-112 bounded per-event lists are display only; every decision reads the whole lists.
- `uefi.py` signature-list parser: list count and entry count are bounded; truncated or oversized lists fail closed.
- `pk_test_key` uses `cryptography`'s certificate loader and is bounded to 16 entries.
- Microsoft dbx in K-1 (D-078): the check is digest based on PCR 2 and PCR 4 events, whatever the event type says. No
  allowlisted shim or GRUB digest is in `DBX_REVOKED`.
- K-10 rejects: a second initrd file (in PCR 9 or in the `initrd` command), the kernel file measured twice, an initrd
  before the kernel file, a second `linux` command, measurements after the initrd, and an `initrd` argument containing
  a space (the count rises, so it fails closed). An empty argument gives a failing GRUB command.
- PM-2: `_num` accepts only real integers, so a string `rawio_holders_total` cannot raise a `TypeError` in `evaluate()`.
- SB-2 and K-1 authority parsing: shim's bare DER and EFI_SIGNATURE_DATA forms are both handled, and an unknown form
  fails closed.
- K-11: PCR 11 extends after `ready` are caught by the AFTER rule; K-11 is shown, not counted, so it cannot change the
  verdict (it is not in `VERDICT_CHECKS`).
- K-6: the protected marker is found anywhere on the command line (fails closed); `systemd.set_credential` is in
  `UNIT_CONTROL`; the credential-import words (D-122) are matched case-insensitively, with `-`/`_` equal and the `rd.`
  form counted.
- The EFI-stub or LoadFile2 initrd path would add PCR 9 events after the initrd, which K-10 fails (THEORETICAL on the
  stub's behaviour).

## Not confirmed

- Ubuntu shim 15.4 (`.previous`, SHA-256 `dbffd70a...`, SBAT `shim,1`, without the CVE-2023-40547 fixes) is in
  `shim-allowlist.json` and is accepted by K-1. By the documented design SBAT revocation is SB-4's concern (not counted).
  A real 15.4 may log `SBAT` rather than `SbatLevel`, in which case K-1 fails anyway. Not tested; no vector of that shim.
- A malformed entry in `boot-files.json` is skipped by `BootFilesList.load`, so a withdrawal written in a malformed entry
  is lost when a sibling entry lists the same kernel. Maintainer error only, not attacker controlled; not tested.
- `initrdmem=` and the kernel's own `initrd=` parameter apply only when GRUB passes no ramdisk; with the count rule as
  intended that cannot happen, but B-1 and B-2 make it possible. Not tested separately.
- By design and not reported as faults: the absence of `systemd.import_credentials=no` is not counted (D-122), and
  deployment-selecting words (`ostree=`, `root=`) are not judged (R10).
