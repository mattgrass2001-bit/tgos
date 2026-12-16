# E-284: the release run reads each image's `.ostree.cfs` digest for K-11 (UNIT, 2026-12-16)

K-11 ([D-115](../../../docs/decisions.md#d-115), [D-121](../../../docs/decisions.md#d-121)) passes only for a
deployment whose `.ostree.cfs` digest is listed in `data/reference/deployments.json`. That list is inside the image, so a
release cannot list its own digest. "Publishing a version" step 4 in
[build-and-test.md](../../../docs/build-and-test.md#publishing-a-version) adds it on `dev` with `tools/deployments.py`
(E-259). This change makes the release run read the digests itself, instead of a step by hand.

- `lab/record-deployments.sh VM FILE` copies `tools/deployments.py` into a new private folder in a running lab VM. It runs
  the copy's `read` there as `sudo python3 -I`, and keeps the JSON in FILE (stderr in `FILE.err`, removed when empty). The
  exit status is the read's.
- `lab/release-test.sh` reads at two points. The first is after the update stage (`deployments-update.json`). The second
  is in the `nvidia` stage, before the end of the run puts the VM back to the snapshot (`deployments-nvidia.json`). Each
  read is judged at once and counts as a stage result.
- `lab/image-install-test.sh` reads the fresh installation (`deployments.json` in `EV`).
- `lab/release_judge.py deployments --to VERSION [--need IMAGE=N] FILE...` judges the reads:
  - each read must show exactly one booted deployment (the JSON value `true`);
  - that deployment must be a TGOS image at the release's version, built with the build id `release`;
  - its digest must be 64 lower-case hex digits, with no problem reported;
  - every read of one image must give the same digest, and `--need` sets how many reads an image needs. That an
    installation from the ISO gives the same digest as an update is not shown yet (D-115's question 2, E-231 step 9);
    should they differ, the run stops and says so.
- `lab/release-all.sh` judges the three reads after step 4, with `--need tgos=2 --need tgos-nvidia=1`, into
  `evidence/M5/VERSION/deployments.txt`, and stops when they fail. The ISO holds only the desktop image, so the NVIDIA image
  has one read.

## Checks

- `tests/test_release_deployments.py`: 28 tests. On `dev` before the change (7b0aea0) all 28 fail (27 failed, 1 error).
- One runs release-all.sh's own lines for the judgement under `lab/lib.sh`'s shell options. With reads that differ, the run
  ends before step 5.
- They include a run of `tools/deployments.py read` on a test sysroot that the tool takes for the running system. The
  tool's own JSON passes the judge.
- They also run `lab/record-deployments.sh` itself, with a stand-in `vm-ssh.sh` that runs the command here and a stand-in
  `sudo` that points the read at a test sysroot. The tests check that the copy of the tool is gone afterwards and that the
  read's exit status comes through.
- Planted faults: 18 of 18 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).

An independent review (Sonnet) found no blocker and four smaller points. All four changed:
- the failure names the unproven assumption, and the step 4 paragraph says it too;
- a read nested too deeply fails cleanly;
- the VM's copy is removed by a trap;
- the test above.

Not shown: a run in the lab. The read has not run on a TGOS system **[UNTESTED]**. The first runs are E-231 steps 8b and 9
on a pin build (build id `dev-...`, so the judge refuses them, which is correct), and then the next release run.
