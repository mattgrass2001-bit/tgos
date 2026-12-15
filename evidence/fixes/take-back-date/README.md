# A date floor for take-back versions (KI-09, D-088, E-176)

UNIT, plus image builds on GitHub without a PC or VM. Written on 2026-12-15.

## The problem

Some PCs have local rpm-ostree changes, such as added packages. rpm-ostree updates such a PC, and it refuses an image whose date is
older than the date of the image the PC runs:

> Upgrade target revision ... is chronologically older than current revision ...; use --allow-downgrade to permit

That message comes from ostree's `_ostree_compare_timestamps` in `src/libostree/ostree-core.c`. ostree accepts a later date or an
equal one. The date is the image's `created` time. ostree-ext gives the ostree commit the manifest's
`org.opencontainers.image.created` annotation, or, without one, the configuration's `created`. That is
`timestamp_of_manifest_or_config` in bootc's `crates/ostree-ext/src/container/store.rs`. Both sources were read on 2026-12-15.

`lab/image-build.sh` sets that time to the Bazzite base's creation time, through `SOURCE_DATE_EPOCH`. 0.1.8 is on a newer base
than 0.1.7. If 0.1.8 turns out bad, a take-back to 0.1.7's base does not reach these PCs. That holds both for `stable` moved back to
0.1.7 and for 0.1.7's code built again on its own base. The release thread saw this in a VM (E-145).

## The change

- `lab/bases.sh` has `IMAGE_DATE_FLOOR=""`.
- When it holds a UTC date such as `2026-12-07T04:44:02Z`, `lab/image-build.sh` uses that date as `SOURCE_DATE_EPOCH` if it is later
  than the base's date. Otherwise it uses the base's date.
- The build stops when the floor is not such a date, or when it is later than now.
- The floor is read only from the repository, so the lab and GitHub build the same image.
- One floor serves both images. A version's two images have dates of their own: 0.1.8's desktop image is dated
  `2026-12-07T04:43:55Z` and its NVIDIA image `2026-12-07T04:44:02Z`. A take-back therefore takes the later of the bad version's two
  dates.
- The image checks now also run when `lab/image-build.sh` or `lab/lib.sh` changes. Before, a change to the build script alone did not
  start them.
- Decision: [D-088](../../../docs/decisions.md#d-088).

## What was shown

| What | How | Result |
|---|---|---|
| Unset, the script asks podman and skopeo exactly what it asked before | [same-command.py](same-command.py): the old and the new script, both with stand-ins, both against `origin/dev` | [same calls, word for word](same-command.txt) |
| The date is the later of the base's date and the floor, for both images; the build context gets the same time | `tests/test_image_date_floor.py`, 23 tests | 23 passed. [19 fail on the old script](old-code.txt); the 4 that pass check what must not change |
| The tests notice faults in the floor | [mutants.py](mutants.py), 22 planted faults | [22 of 22 caught](mutants.txt) |
| The tests pass when the floor is set, as in a take-back's own release run | same script, first line | [passes](mutants.txt) |
| The floor reaches the image's date on GitHub | PR 79's image check with the floor set to `2026-12-15T00:00:00Z` (commit 8361ecf, undone in the next commit) | Run 49575429617: both images got `created` `2026-12-15T00:00:00Z` in the configuration, in every new history entry and in the manifest's `org.opencontainers.image.created` annotation, and the log said "image date: the date floor of lab/bases.sh, 2026-12-15T00:00:00Z, which is later than the base's date 2026-12-07T04:43:55Z" (NVIDIA: `04:44:02Z`). Digests `sha256:cb28c940...` (tgos) and `sha256:6fb5736f...` (tgos-nvidia), unlike the baseline. The baseline run 49569819463 had the bases' dates in the same places |
| Unset, GitHub builds the same images as before | PR 79's image check before the change (309ab40) and after it | The same digests, bit for bit: `tgos` `sha256:fadc77664d24b46307bebf9aaa78760afae6c7a475bdebe1021c7c8e61017094` and `tgos-nvidia` `sha256:bf005252cc7e539988e4022c0d3cfda5f21ff400363f2d0e1fd558c45cc234c2`, in the baseline run 49569819463 (309ab40, the old script) and in run 49577941957 (adea9dc, the new script with the floor unset). Both builds were of the same build context: `dev` moved between them only by documents and evidence (0a90a9e) |
| Independent review | [review.md](review.md) | "not ready" before its points were changed: one floor for two dates (high), a test that would have stopped a take-back's release run (high), records missing (medium), test gaps (medium), no upper bound (low) |

## Not shown

- That a PC with local rpm-ostree changes takes a version built with the floor was seen since in a VM (E-200, VIRTUAL,
  [record](../../M5/0.1.8/layered-update-0.1.7-floor/README.md)): `lab/layered-update-test.sh 0.1.8 cowsay 0.1.7-floor` with an image
  from `lab/takeback-image.sh`. Before that it rested on the ostree source above and on E-055. Still not shown: a PC, the NVIDIA image,
  and a release through GitHub.
- The build cannot check that the floor covers both of the bad version's images, because it does not know their dates. The comment
  in `lab/bases.sh` and D-088 say which date to take. A check in the step that gives a version to all PCs could compare the dates of
  the current `stable` and the new one. That step belongs to the release process, and nothing was changed there.
- `lab/release-build.sh` filters the build's log, so a person sees the "image date:" line only in the build's record (`image-build.txt`,
  line "image date:"), not on the screen.
