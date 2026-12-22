# E-374: check K-12, the kernel modules in IMA's list against the release's own (UNIT on VIRTUAL recordings)

In a cloud container on `dev` after `b29d7d8` (E-373), 2026-12-22. The decision is [D-133](../../../docs/decisions.md#d-133)
(parts 1 and 2 built, part 3 proposed); the feasibility note is E-373
([research](../../../research/ima-module-attestation.md), [record](../README.md)).

## What was built

- `data/reference/kernel-modules.json`: for the kernel `7.3.6-ogc4.1.fc45.x86_64`, the SHA-256 of each of the 5,140
  module files of the published 0.1.8 images `tgos` and `tgos-nvidia`, and of the 39 compressed modules' unpacked
  contents (602 KB). Its format, limits and release step are in
  [data/reference/README.md](../../../data/reference/README.md) and
  [build-and-test.md](../../../docs/build-and-test.md#publishing-a-version).
- `tools/kernelmodules.py` `read`, `add` and `verify`: reads a mounted build (`--root`, regular files only) or a published
  image from the registry (each layer checked against its digest; whiteouts, opaque directories, hard links and
  symbolic links handled as an overlay would; a write through a link near the modules directory is refused).
- `src/tgos/policy/kernelmodules.py` (the list and `judge()`) and check K-12 in `src/tgos/policy/checks.py`, shown and
  not counted. `BootSeal` now carries the entries that PCR 10 binds, only when the seal is `ok`; the verifier and
  `tgos status` pass them to the check. The dashboard shows K-12 with the other hardening rows.

## What was shown

- The list, read twice from the registry: the second time with the final reader (after the review's fixes), and the
  result was byte for byte the same ([list-build.txt](list-build.txt)).
- On the genuine 0.1.8 recordings (VIRTUAL lab VMs, `tests/vectors/`): the protected start gives K-12 `warn`, with all
  102 module entries listed and no critical data recorded; the verdict does not change. The same through the real
  verifier with a simulated TPM. Each of the 102 entries of the 7.3.5 recordings is unknown to the 7.3.6 list.
- `tests/test_kernel_modules.py`, 82 tests: the list and its limits, `judge()` on every kind of entry, each status of
  K-12, the seal's entries in both of its paths, the local collector, the real verifier (only the bound entries are
  judged, and only with an intact seal), the tool on a root and on registry layers, and the review's points.
- On the code before E-374 (`d1cdf4b`), 30 of the 82 tests fail, every test of the check and its wiring among them; the
  52 others test only the new files ([old-code.txt](old-code.txt)).
- Planted faults: 64 of 64 caught ([planted-faults.txt](planted-faults.txt),
  [tools/planted_faults.py](tools/planted_faults.py)). The first run caught 58
  ([planted-faults-first-run.txt](planted-faults-first-run.txt)): two faults had changed the same text in K-11's check
  (the tool now requires the text to occur once), and four showed missing tests (a 32-byte digest that is not SHA-256,
  K-12 with entry 1 naming another kernel, the local note, the detail's cap of three reasons, and entries the IMA list
  holds after the quote). Those tests were added.
- An independent review found eight points; each was taken ([review/REPORT.md](review/REPORT.md), the reviewer's tests
  [review/test_review_k12.py](review/test_review_k12.py)).
- The whole unit suite passed: 7,828 passed, 70 skipped ([suite.txt](suite.txt)).

## Not shown

- K-12 on a PC. *Later:* lab case G ran it in a lab VM (VIRTUAL, [records](../vm/README.md)): `pass` on a protected start,
  after `modprobe` and after a module loaded from memory; its `fail` was not tried there.
- Whether TGOS's own initramfs (D-115) keeps module files byte for byte: the recorded starts used the base's initramfs.
  Lab case G's build had TGOS's own, and every module file in IMA's list was listed; which of them the initramfs loaded was
  not recorded.
- `pass`: no recorded start measured critical data. `pass` was seen only on entries built in the tests.
- The `tgos-nvidia` image's starts: none is recorded.
