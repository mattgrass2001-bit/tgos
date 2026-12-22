# E-257: `tools/bootfiles.py --registry` reads the layers TGOS's own build added (UNIT; published images read)

Cloud container, `dev` at `e2b98ac`, 2026-12-16.

## The fault

`tools/bootfiles.py read|add --registry` gives the kernel and initramfs digests that K-10's list
(`data/reference/boot-files.json`) holds for a release. It streams only the layers whose history names `rpm/kernel-core` or
`initramfs.img`, the way Bazzite's chunked images are cut. A TGOS image is its Bazzite base plus the layers of TGOS's build
(`image/Containerfile`: one `RUN` of `image/build/build.sh`, then `bootc container lint`), and those carry no such label. The
independent review of E-254 named the general case: a later layer that replaces a labelled file is not seen
([RG-1](../ki150/gate/review/REPORT.md)).

Up to 0.1.8 this did not matter, because TGOS leaves the base's kernel and initramfs alone. The deployment pin
([D-115](../../../docs/decisions.md#d-115)) builds TGOS's own initramfs in that `RUN` layer. From then on the old reader
reads the base's labelled initramfs for a TGOS image, and `add` would have appended the TGOS release to the base's entry
("listed already; release added"), without an error. Every PC of that release would then measure an initramfs that no
verifier lists: K-10 FAIL, `not_met`.

## The change

`registry_boot_files()` now also reads every layer that TGOS's build added, in layer order:

- An image that carries any `io.tgos.*` label must name its base, pinned by digest, in `io.tgos.base.image`. The reader
  fetches that base's config. The base's uncompressed layer digests (`rootfs.diff_ids`) must be the first of the image's,
  and at least one layer must follow them. Those later layers are TGOS's. The compressed layers cannot be compared: the base
  publishes zstd layers, and the published TGOS images have gzip ones.
- A regular file at `usr/lib/modules/<version>/{vmlinuz,initramfs.img,config}` in a TGOS layer replaces the labelled one. A
  later TGOS layer wins over an earlier one.
- In a TGOS layer, the reader refuses ("mount the image and use --root") any of these:
  - a whiteout or an opaque marker that deletes or empties one of those files or a directory above them (`/`, `usr`,
    `usr/lib`, `usr/lib/modules`, `usr/lib/modules/<version>`);
  - a link, a hard link or a directory at a boot file's path;
  - anything other than a directory at one of those directory paths;
  - a member below a link that a TGOS layer made, or below `lib/` (review RR-1 and RR-2).

  For such a layer only the merged file system tells what a PC boots. A whiteout elsewhere is no reason, even inside
  `usr/lib/modules/<version>/kernel/`.
- Member names are normalised (`./usr/x`, `/usr/x` and `usr/x` are one path). The old `lstrip("./")` turned `./.wh.usr`
  into `wh.usr`.
- An image without any `io.tgos.*` label (a Bazzite base) is read as before.

What stays open: within the base, an unlabelled layer that replaced a labelled file is still not seen (RG-1 for the base).
The reader hashes the compressed layers it streams as the manifest names them. It does not check that each one's
uncompressed content has the `diff_id` the config names; a pull checks that. The image build reads the finished image's own
files (`check_image_root`), so an image whose files differ from the list stops there.

The release steps changed with it (`docs/build-and-test.md`, "Publishing a version"). The release is added to the list in
the new step 4, before `stable` moves. Until now that came after (old step 7), so PCs following `stable` could get `not_met`
from a verifier that did not know the release yet. Each image is read by its digest in `release/tested-images.json`. The
release thread asked for both changes.

## Independent review

A Sonnet reviewer, given the diff and the tests but not this record, tried to make the reader return digests that differ
from the merged file system without refusing ([REPORT.md](review/REPORT.md), [its tests](review/test_review_registry.py)).

| Id | Severity | Finding | What was done |
|---|---|---|---|
| RR-1 | medium | A TGOS layer that makes a link (`usr/lib/alias -> modules`) and then writes `usr/lib/alias/<version>/initramfs.img` is applied through the link by an extracting tool; the reader skipped the path | Fixed: a member below a link that a TGOS layer made (in the same or an earlier TGOS layer, and not replaced since) is refused, wherever it is. No build writes such a member. 4 tests and a control |
| RR-2 | medium-low | Fedora's `/lib` is a link to `usr/lib` (usr-merge), so `lib/modules/<version>/initramfs.img` in a TGOS layer can be a boot file | Fixed: a member below `lib/` in a TGOS layer is refused. 1 test |
| RR-3 | low | `Labels` (or the config's `config`) of another type than an object crashed with AttributeError | Fixed: a clean refusal. 3 tests |
| RR-4 | low | An image built by TGOS that carries no `io.tgos.*` label is read like a base | Recorded: it cannot be told from the config; every TGOS image has the labels (`image/Containerfile`), and the build's `check_image_root` reads the finished image |
| RR-5 | low | The base's layers in the image are not checked against `diff_ids` | Recorded above under "What stays open" |

The reviewer's three tests pass after the fixes. The reviewer found sound: the whiteout, opaque marker and link checks; the
normalisation of `./`, `/`, `//` and `..`; long names; duplicates in one layer (the last wins, as in tar); every refusal of
§3; and the unchanged reading of a plain Bazzite image.

## Evidence

| File | What |
|---|---|
| [old-code-new-tests.txt](old-code-new-tests.txt) | `tests/test_bootfiles_own_layers.py` against the tool of `e2b98ac`: 45 failed, 4 passed (the four `test_control_*`) |
| [planted-faults.txt](planted-faults.txt) | 17 of 17 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)) |
| [live-published-images.txt](live-published-images.txt) | All six published images (0.1.6 to 0.1.8, both variants) read from ghcr.io with the changed tool ([tools/live_check.py](tools/live_check.py)). Each has 258 layers, and TGOS's own are 256 and 257. The tool streamed the kernel-core layer, the initramfs layer and those two, and the digests equal the list's. |
| [suite.txt](suite.txt) | The whole unit suite after the change |

The tests use a fake registry, not the network. There are 49 of them:

- §1: a TGOS image whose layer replaces the initramfs, the kernel or the config, and a kernel only in a TGOS layer.
- §1: two TGOS layers, and three spellings of member names.
- §1: `add` puts the TGOS initramfs in a new entry, not under the base's.
- §2: 13 whiteouts and opaque markers, 7 links or wrong types, and controls for whiteouts elsewhere and for directory
  entries.
- §3: first layers that are not the base's, no layer above the base, layer digests that do not pair with the layers, a TGOS
  image whose base is missing, given by tag or empty, and the base fetched by its digest.
- §4 (review): members below a link a TGOS layer made or below `lib/`, configs of odd shape, and a control.

Not shown: an image that TGOS's build actually changed. That comes with D-115's first build on `dev`. Read it with
`tools/bootfiles.py read --registry` and compare with the build's `initramfs-tgos.txt`.
