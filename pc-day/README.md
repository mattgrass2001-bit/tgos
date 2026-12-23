# Whole-PC tests of 2026-12-23

Raw output of cases of `lab/edge-cases.py`. All of it is **VIRTUAL**: each case ran in a VM with Secure Boot, a virtual TPM and an IOMMU, in the lab's container on the development PC. Nothing here was seen on
real hardware.

| Folder | What ran | Case | Result |
|---|---|---|---|
| `this-build/` | a developer build of 0.1.10 (build id `pc-day`) with changes that were not on `dev` yet, among them D-304 and D-305 | `an-older-version-does-not-come-by-itself` | PASS, 17 of 17 checks |
| `0.1.9/` | the published 0.1.9 (`sha256:739541a962cb...`), for comparison | `the-networks-services-keep-only-what-they-use`, as of commit `d0baed9f` | FAIL, 27 checks passed and 4 failed. Expected: the 4 ask for the limits of D-306, which 0.1.9 does not have |

- `prepare.txt` in each folder is the start of the same run: which image it was, and that it was healthy before the case began.
- The commits that the first lines name (`7cdd75a5`, `40ed8a4d`) are not in this repository. They differ from commits that are there only in the lab's scripts for this day.
- D-304, D-305 and D-306 are decision records of changes that are not merged yet, so `docs/decisions.md` does not have them on this branch.
- Not shown here: the network services' case on a build that has the limits. It runs again with their repaired form.
