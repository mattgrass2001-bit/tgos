# The cases of the 1.0 list on the base of 0.1.10

`lab/edge-cases.py` on GitHub's machines, with a virtual TPM (VIRTUAL). Each file is the output of one case; what a case does stands in its description
(`python3 lab/edge-cases.py list`, and the text above each case). Which requirement it belongs to is in [the 1.0 list](../../../../docs/release-criteria-1.0.md).

## On the developer build of `6294a11e`

This build has the whole base (kernel 7.3.9, GRUB 2.12-84), but it still called itself 0.1.9, and it lacked the repairs that came afterwards
(KI-235 for full disks, TGOS's icon). [Run 51196414541](https://github.com/mattgrass2001-bit/tgos/actions/runs/51196414541), 2026-12-22 and 23. The outputs are in [earlier-build/](earlier-build/): 16 cases, all passed.

Four more answers of this run are not counted, because the run was asked wrongly or a case did not know 0.1.9:

| Case | What it said | Why |
|---|---|---|
| `a-new-grub-with-the-update`, both variants, from 0.1.9 | GRUB 2.12-84 arrived, SB-5 and K-10 passed; then `ujust tgos-updates back` did not go back | Both versions were called 0.1.9, so the command could not tell which one is newer, said so and changed nothing. It runs again on a build that is called 0.1.10 |
| `an-old-version-loads-one-that-hangs`, from 0.1.9 | the update stopped at its four starts, then 0.1.9 started by itself, stayed, and took the next version | The case expected what 0.1.8 does: five starts, and a person who chooses the older version. It knows both now |
| `a-single-version-that-fails-its-check` | "this PC has more than one version" | It needs a PC without an update, and stood in a line with updates |
