# E-259: the tool that lists a release's deployment for K-11

UNIT, in a cloud container, 2026-12-16. No release has been listed with it, and it has not run on a TGOS system or a lab
VM.

## Why

K-11 ([D-121](../../../docs/decisions.md#d-121)) passes only for a deployment whose `.ostree.cfs` digest is in
`data/reference/deployments.json`. That list is inside the image, and so is one of the files the digest covers: a release
cannot list its own deployment. The release steps therefore add the digest afterwards, on `dev`, from the lab VMs that
the release run installed or updated ([build-and-test.md, Publishing a version](../../../docs/build-and-test.md#publishing-a-version),
step 4). Until this change there was no tool for that step, and the list was empty with no way to fill it.

## What the tool does

[`tools/deployments.py`](../../../tools/deployments.py):

- `read [--sysroot DIR]` lists every deployment under `DIR/ostree/deploy/*/deploy/<commit>.<serial>`: its image (from the
  variant in `usr/share/tgos/image-info.json`), TGOS version, image version and build id, the SHA-256 of its
  `.ostree.cfs`, and on the running system which one the kernel's `ostree=` argument booted. It needs only Python's
  standard library, so a copy of the file runs alone in a lab VM.
- `add --image NAME --release VERSION --cfs-sha256 HEX` adds a digest read elsewhere. `add --sysroot DIR` reads it from a
  deployment (a VM's disk mounted on the lab host) and refuses another image, another version, a build id other than
  `release`, a link anywhere between `DIR` and the files it reads, a file that is not a regular file, and a file without
  composefs's header (offset 0) and EROFS's superblock (offset 1024).
- `add` refuses a digest listed for the other image, a withdrawn entry, and an entry whose `releases` is not a list. It
  writes the list only after the real loader (`DeploymentList.load`) has read the result without a problem.
- `verify` fails on a missing or unreadable list, a skipped entry, an image that is not `tgos` or `tgos-nvidia`, and a
  digest listed twice.

One test lists a digest with `add` and then runs K-11's own `judge` on a PCR 11 log that measured it: it passes.

## Evidence

| File | What it shows |
|---|---|
| [old-code-new-tests.txt](old-code-new-tests.txt) | the 62 tests on `dev`'s tree at `c4ebea4` (PR 167's head), which has no tool: 2 failed, 60 errors |
| [review-fixes-old-code.txt](review-fixes-old-code.txt) | the same tests on the tool as it was first reviewed (`3e6a3f9`): 20 failed, 42 passed. These are the tests for the review's findings |
| [planted-faults.txt](planted-faults.txt) | 31 faults planted in the tool one at a time ([tools/planted_faults.py](tools/planted_faults.py)), all 31 caught |
| [suite.txt](suite.txt) | the whole unit suite on `dev` `e8ff90a` with this change: 6722 passed, 67 skipped |
| [review/REPORT.md](review/REPORT.md), [review/test_review.py](review/test_review.py) | the independent review (Sonnet) of `3e6a3f9` and its tests |

## Review

| Finding | What | Answer |
|---|---|---|
| RD-1 (medium) | any build id except `dev...` counted as a release build | fixed: only `release` (the id of `lab/release-build.sh` and of GitHub's release build) |
| RD-2 (medium) | a deeply nested `image-info.json` crashed `read` with RecursionError, hiding the other deployments | fixed: such a file gives no image information |
| RD-3 (low) | only the last part of a path was checked for links | fixed: files are opened one directory at a time with `O_NOFOLLOW`, and a deployment reached through a link is not read |
| RD-4 (low) | text from the deployment reached the terminal unescaped | fixed: shown with `repr()`, at most 80 characters |
| RD-5 (low) | an entry with `"releases": null` crashed `add` | fixed: refused with a message |
| RD-6 (low) | a copy at `/tmp/x/deployments.py` imported a `tgos` package that another user put in `/tmp/src` | fixed: `read` imports nothing outside the standard library; `add` and `verify` refuse to import from a directory anyone may write. The reviewer's test, with a planted package in a directory only its owner can write, still imports it: that needs the same access as changing the tool itself |
| RD-7 (low) | adding a release to a withdrawn entry looked like success | fixed: refused, since K-11 refuses a withdrawn entry for every release; a release listed already is reported as such |
| RD-8 (low, not shown) | a device node opened without `O_NOCTTY` | fixed: `O_NOCTTY` added |
| RD-9 (low) | `booted` compared names only; a `.new` file left behind after an error; no `fsync` | fixed: compared by resolved path; the staged file is removed in every case; `fsync` before the rename |

## Not shown

- The tool on a TGOS system, a lab VM or a mounted VM disk; a real `.ostree.cfs` (the tests build files with the two
  magic numbers read from libcomposefs's and Linux's source).
- That the digest of a deployment installed from TGOS's ISO (Anaconda) equals that of an updated VM. E-231 step 6 compared
  a bootc-image-builder install with an update (VIRTUAL); the ISO case is the release thread's E-231 step 9.
