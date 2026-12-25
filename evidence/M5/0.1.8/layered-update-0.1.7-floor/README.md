# A VM with an added package takes a take-back image built with the date floor (E-200, VIRTUAL, 2026-12-15)

**It works.** A 0.1.7 VM with a layered package (`cowsay`) took 0.1.8 through its daily update. When `stable` went back to the
plain 0.1.7 image, it refused it, as in E-145. When `stable` then moved to a rebuild of 0.1.7 dated with 0.1.8's later image date
(`tgos:0.1.7-floor`), the next daily update loaded it without `--allow-downgrade`. After a restart the VM ran 0.1.7 with `cowsay`
still layered, `met_on_virtual_tpm`. This is KI-09's take-back with the floor of [D-088](../../../../docs/decisions.md#d-088), seen for
the first time. Before, it rested on ostree's source and E-055 (E-176, [UNTESTED]).

**Level: VIRTUAL**, one run in the development PC's lab; nothing on a PC. `lab/takeback-image.sh` and the take-back step of
`lab/layered-update-test.sh` were written in a cloud container without a lab and ran here for the first time; neither needed a change.
The rest of `layered-update-test.sh` is E-145's. `dev` at `233b544`.

## How it ran

- [e200.sh](../../takeback/v0.1.7/e200.sh), in the lab container, from its own clone of the repository (`/srv/tgos-lab/work/dev-checkout`).
  It first moved that clone from `0a90a9e` to `233b544`. The clone's earlier changed and untracked files (E-170's image-build
  records, copies of E-147's evidence) were moved to `/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e200` (8 entries) and
  not deleted.
- `lab/layered-update-test.sh` takes the lab's v0.1.7 build from `localhost/tgos:dev`. Since E-170 that tag holds a build of `dev`.
  For this run only, `e200.sh` gave the tag to the v0.1.7 build (`localhost/tgos:0.1.7-lab`, image `fc214f51…`, version 0.1.7). It
  kept E-170's image as `localhost/tgos:dev-0a90a9e` and gave the tag back to it at the end. Both steps are printed in the run's
  output ([e200.log](../../takeback/v0.1.7/e200.log), lines 1-10 and the end). The first try ([e200-try1.log](../../takeback/v0.1.7/e200-try1.log))
  had no `HOME`. Git refused the clone, so the clone was not moved and nothing was kept aside. The script, which does not stop at an
  error, then swapped the tags. It did not find `lab/takeback-image.sh` in the unmoved clone (exit 127), and gave the tag back. The
  second try set `HOME=/root`.
- **1. The take-back image:** `lab/takeback-image.sh v0.1.7 2026-12-07T04:44:02Z`
  ([takeback-image.txt](../../takeback/v0.1.7/takeback-image.txt), build records in [build/](../../takeback/v0.1.7/build/)).
  - It made a worktree of `v0.1.7` (`b6a30b4`). Its only change: the floor block of today's `lab/image-build.sh` after the tag's
    `SOURCE_DATE_EPOCH` line, with `IMAGE_DATE_FLOOR="2026-12-07T04:44:02Z"`. The git diff is in the output.
  - It built on 0.1.7's own base: `ghcr.io/ublue-os/bazzite@sha256:b0c3d992…`, Bazzite 45.20261125, created 2026-11-25T15:40:35Z.
  - Result: `localhost/tgos:takeback-0.1.7`, created `2026-12-07T04:44:02Z` (`SOURCE_DATE_EPOCH` 1796618642), `io.tgos.version`
    0.1.7, with boot-path check `missing: 0`.
  - It was pushed, signed with the lab update key, as `registry.tgos.lab:5000/tgos:0.1.7-floor`, digest `sha256:c8d4fe7f…`.
- **2. The update flow:** `lab/layered-update-test.sh 0.1.8 cowsay 0.1.7-floor`, with E-145's flow first and then the new step
  ([layered-update.txt](layered-update.txt)).

## What it showed

| Step | Seen |
|---|---|
| The registry's images and dates | `tgos:0.1.7` 2026-11-25T15:40:35Z, `tgos:0.1.8` 2026-12-07T04:43:55Z (the lab's 0.1.8, `sha256:9a5aacfd…`), `tgos:0.1.7-floor` 2026-12-07T04:44:02Z |
| 0.1.7 with `cowsay` layered follows `stable`; bootc calls it incompatible | `rpm-ostree install cowsay`, restart, `LayeredPackages: cowsay`; `bootc upgrade --check` refuses (local rpm-ostree changes) |
| `stable` → 0.1.8: the daily update, as its timer starts it | uupd: "Using rpm-ostree fallback as system driver", `rpm-ostree upgrade`, 103 layers, "Updates Completed Successfully" |
| The restart into 0.1.8 | booted `45.20261207-tgos.0.1.8`, `sha256:9a5aacfd…`, `LayeredPackages: cowsay`; `rpm -q cowsay` and `/usr/bin/cowsay`; greenboot success; `tgos status` exit 3 and `tgos attest` exit 3: `met_on_virtual_tpm`, authenticated, protected ([status.json](status.json), [attest.json](attest.json)) |
| `stable` back to the plain 0.1.7 | uupd failed three times ("... is chronologically older than current revision ..."), then `start-limit-hit`, no layer fetched; 0.1.8 stays booted (as E-145) |
| `systemctl reset-failed uupd.service`, `stable` → `0.1.7-floor`, the daily update as its timer starts it | uupd: "System module has completed", "Updates Completed Successfully", 1 layer fetched. Loaded: `45.20261125-tgos.0.1.7 (2026-12-07T04:44:02Z)`, `sha256:c8d4fe7f…`, staged, "Diff: 4 upgraded, 325 downgraded, 3 removed, 1 added", `LayeredPackages: cowsay`. No `--allow-downgrade` |
| The restart into the take-back | booted `45.20261125-tgos.0.1.7 (2026-12-07T04:44:02Z)`, `sha256:c8d4fe7f…`, `LayeredPackages: cowsay`; `rpm -q cowsay` and `/usr/bin/cowsay`; `IMAGE_VERSION="45.20261125-tgos.0.1.7"`; `tgos status` exit 3, `met_on_virtual_tpm` ([status-takeback.json](status-takeback.json)) |

After the take-back the boot menu holds the take-back and 0.1.8 (the run's last `rpm-ostree status`).

## What to know

- The take-back's version text is the same as the original 0.1.7's: `45.20261125-tgos.0.1.7`. `rpm-ostree status` tells the two apart
  only by the date in parentheses and the digest. A real take-back is a new version with its own number and its own release run (D-088).
  This lab image reused 0.1.7's number, as `lab/takeback-image.sh` does by design.
- The step before the take-back has to clear uupd's failed state (`reset-failed`). The refused runs had left the service at
  systemd's start limit. On a PC the next day's timer run is expected to start afresh; that was not shown here.

- On this path 0.1.8's `tgos-update-kargs` (KI-08's fix) ran after the update to the take-back and found nothing to change: "45.20261125-tgos.0.1.7
  already has the kernel parameters of its kargs.d" (layered-update.txt). Both versions have the same protected parameters.

An independent review of these records (two reviewers, each followed by an agent that tried to refute its findings) found 16
points, all confirmed and handled ([review.md](review.md)).

## Not shown

- A PC (PHYSICAL), and the NVIDIA image: `takeback-image.sh` built only the desktop image. Its floor is the later of 0.1.8's two
  image dates (build-and-test.md); the lab's 0.1.8 desktop image is dated 04:43:55, before it.
- A take-back published through GitHub's release workflow and `stable` on ghcr.io: here the lab registry and the lab key stood in.
- A full comparison of the take-back's file system with 0.1.7's. The build records agree apart from dates: the build context has the
  same digest (`919b0658…`) as the release build of 0.1.7 ([image-build.txt](../../../M4/0.1.7/desktop/image-build.txt)) and the
  lab's v0.1.7 build `fc214f51…` ([its record](../lab-rebuild-0.1.7/records-of-the-v0.1.7-scripts/M4/image-build.txt)). The size
  equals the lab build's, and the build id is `dev-20261215` (the release's is `release`, because `takeback-image.sh` gives none).
  The VM fetched one new layer of 1.2 MB for it ("custom layers needed: 1").
- An attestation in the take-back's start: only the local `tgos status` ran there. The attestation in
  [status-takeback.json](status-takeback.json) is the one of the 0.1.8 start before it.
- A take-back to an older base on a PC without layered packages (bootc's path): not tried here. KI-09 is about PCs with layered packages.
- The next day's timer run after the refused runs, without `reset-failed`.
