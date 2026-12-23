# Reference values for the kernel and the initrd of each release (E-211, K-10, D-106)

Roadmap task 6, threat-model risk R10. Done on `dev` on 2026-12-15 for 0.1.9 (unreleased) in a cloud container: no VM, no PC.
Levels: the rule is UNIT, run on genuine lab boots (VIRTUAL vectors); the list was read from the published images over the
network. Decision: [D-106](../../../docs/decisions.md#d-106). Tests: `tests/test_boot_files.py`.

## What changed

- `data/reference/boot-files.json`: per release and image variant, the kernel's Authenticode digest (PCR 4), the SHA-256 of
  the kernel file and of the initrd (PCR 9). 0.1.6 and 0.1.7 boot kernel `7.3.5-ogc3.1.fc45.x86_64`, 0.1.8 boots
  `7.3.6-ogc4.1.fc45.x86_64`; each kernel has one initramfs per image (`tgos`, `tgos-nvidia`).
- `src/tgos/policy/bootfiles.py`: the list, its loader (fail closed), the rule, and the build's gate.
  `src/tgos/policy/checks.py`: check K-10, counted in the verdict, n/a without `tgos.mode=protected`.
  `src/tgos/policy/measured.py`: PCR 9's digest sequence and the bound PCRs. `src/tgos/policy/authenticode.py`: the PE
  Authenticode digest, moved from `tools/refvalues.py` (which imports it from there).
- `image/build/build.sh` section 8b: the build stops when the image's own kernel or initramfs is not listed for its variant.
- `tools/bootfiles.py`: `read`, `add` and `verify`, from a registry image (every digest checked; gzip and zstd layers) or an
  image root. `docs/build-and-test.md`, "Changing the base", says when to run it.
- The dashboard shows K-10 with the kernel checks and a tile; `data/games/games.yaml`'s EAC profile ends with K-10.

## Where the values come from

| File | What |
|---|---|
| [fetch2-tgos-0.1.6.json](fetch2-tgos-0.1.6.json) ... [fetch2-tgos-nvidia-0.1.8.json](fetch2-tgos-nvidia-0.1.8.json) | First reading: the kernel and initramfs layers of the six published images, streamed from ghcr.io by a scratch script, [fetch2.py](fetch2.py), with `tools/refvalues.py`'s Authenticode code |
| [registry-tgos-0.1.8.json](registry-tgos-0.1.8.json), [registry-base-desktop-0.1.8.json](registry-base-desktop-0.1.8.json), [registry-base-nvidia-0.1.8.json](registry-base-nvidia-0.1.8.json) | `tools/bootfiles.py read --registry` of the published 0.1.8 desktop image and of the two Bazzite bases of 0.1.8: the bases give the same values as the images, so a base change can add its entries before any TGOS image is built |
| [review/independent-tgos-nvidia-0.1.7.json](review/independent-tgos-nvidia-0.1.7.json), [review/independent-tgos-0.1.8.json](review/independent-tgos-0.1.8.json) | The reviewer's own reading with its own Authenticode code: equal |

The list's values equal the PCR 4 and PCR 9 digests of two genuine lab boots in Protected Gaming Mode:
`tests/vectors/tgos-dev-protected` (the base of 0.1.6 and 0.1.7: PCR 9 #88 `4da7444c...` the kernel file, #93 `82821ce6...`
the initrd, PCR 4 `ddc846e0...`) and `evidence/M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected` (0.1.8: #96 `bdf8e89d...`,
#101 `25cacde1...`, PCR 4 `b063c38e...`). So GRUB measures the raw file SHA-256 (VIRTUAL). No NVIDIA boot was measured.

## Tests on the old code

[tests-on-8054a83.txt](tests-on-8054a83.txt): the first 47 tests of `tests/test_boot_files.py` on `dev` `8054a83`, without
`tests/conftest.py`, the list and the tool: 45 fail, the 2 controls pass. Most fail by `ImportError` or a missing K-10, which
shows that the check is new; the planted faults below measure what each test catches.

## Independent review

A reviewer who did not write the change reviewed `85b48a2` ([report](review/REPORT.md)). No forged log got past the rule
(relabelling the initrd's measurement `EV_NO_ACTION` or moving it to an unquoted PCR fails the quote and K-10). 13 findings:

| Finding | What was done |
|---|---|
| RB-1 (high, scope): without `tgos.mode=protected` an exchanged initrd keeps `met`; `ostree=` is not read | Decided in D-106 (judged like any distribution, D-009); R10 and KI-29 say so |
| RB-2 (medium): an older deployment's list undid a withdrawal | Fixed: a withdrawal in any list refuses the kernel |
| RB-3 (low): local status reads any list under `/ostree/deploy` | Recorded: threat-model §4.4 (local status trusts root) |
| RB-4 (low): docstring wrong for a verifier on a TGOS host; tests not hermetic there | Fixed: docstring; `tests/conftest.py` makes every test a non-ostree machine |
| RB-5 (low): PCR 9 not tied to GRUB's `initrd` command | Fixed: GRUB's last `initrd` command must name as many files as the entry |
| RB-6 (low, privacy): the verifier's path in every signed result | Fixed: results name the file, its entry count and SHA-256 |
| RB-7 (low): dashboard, docs and records | Fixed |
| RB-8 (medium): an initramfs built on the PC fails; the fix ends a TPM disk unlock | Filed as KI-135; the remediation says it |
| RB-9 (note): false-fail risks | In D-106's consequences |
| RB-10 (low): test gaps | Tests added for each surviving fault |
| RB-11 (low): tool details | Fixed: `add` writes only a list that verifies; symbolic links are refused; errors are messages |
| RB-12 (note): PCR 4 and 8 binding | Fixed: K-10 passes only with PCR 4, 8 and 9 bound |
| RB-13 (note): "real boots" for lab VMs | Fixed: "genuine lab boots (VIRTUAL)" |

The review's own tests on the fixed code: [review-tests-after-fixes.txt](review-tests-after-fixes.txt). The demonstrations of
fixed findings (RB-2, RB-5, RB-6, RB-7, RB-12) now fail and the two strict expected failures now pass, as a fix should make
them. Two other changes are expected too: `test_holds_an_entry_with_two_initrds_needs_both_and_nothing_else` appends a second
initrd measurement without a GRUB `initrd` command that names two files, which RB-5's fix refuses; and
`test_rb3_demo_any_file_under_the_deploy_root_counts_locally` plants its list beside an installed list that withdraws the same
kernel, which RB-2's fix lets win. RB-3 itself stands (a planted list without a withdrawal elsewhere still counts locally).

## Planted faults

[planted-faults.py](planted-faults.py), [result](planted-faults.txt): the review's 16 faults adapted to the fixed code plus 9 in
what the fixes added. `tests/test_boot_files.py` catches 23 of 25 (F07 after a test was added for it). F10 (the union keeps
duplicates) and F16 (the last of several kernel measurements taken) cannot change a result: a withdrawal wins in the rule
itself, and two kernel measurements fail before the position is read.

## Not shown

- K-10 has not run on a physical boot, and no NVIDIA image's boot was measured.
- A boot without `tgos.mode=protected` is judged without K-10; the deployment and user space are not pinned (R10).
- A future GRUB or kernel that measures more into PCR 9 after the initrd would fail K-10 (fails closed); the release run in
  the lab would show it.
- The build gate ran only on made-up image roots (the review's [gate run](review/gate-run-85b48a2.txt)) and in the pull
  request's image builds on GitHub.
