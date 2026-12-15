# The job "stable" warns when the new version is dated before the current one (E-149, UNIT)

**Why.** A PC with local rpm-ostree changes (added packages, overrides) is updated by rpm-ostree, which refuses an image dated
before the one it runs. An image's date is its Bazzite base's creation time unless `IMAGE_DATE_FLOOR` in `lab/bases.sh` sets a
later one (KI-09, D-088, E-176). So moving `stable` back from 0.1.8 to 0.1.7 reaches every PC except those (E-145, VIRTUAL).
Before this change the run that moves `stable` said nothing about it.

**What changed.** `.github/scripts/stable-in-container.sh`, in `check()` after the signature checks and only when `stable`
already names a version: it reads the date of `NAME:VERSION` (without a login, as a PC does) and of `NAME:stable`, and prints
both. When the new one is earlier, it prints a GitHub warning for that image that names KI-09 and the floor. It moves `stable`
all the same: the other PCs do go back, and a take-back without a floor can still be the right call. When a date cannot be
read, it warns that this is not known, and moves on.

**Shown.**

- [real-registry.txt](real-registry.txt): the function against ghcr.io, read-only and without a login, with the real 0.1.7 and
  0.1.8 images. Back to 0.1.7 warns for both images (`2026-11-25T15:40:35Z` and `15:40:48Z` against `2026-12-07T04:43:55Z` and
  `04:44:02Z`); 0.1.8 over 0.1.8 does not.
- `tests/test_update_source.py`: 11 new cases. Earlier, equal and later dates, and a date 7 s later; four kinds of unreadable
  date; no `stable` yet; and each image against its own date: 0.1.8's NVIDIA image is dated 7 s after its desktop image, so a
  take-back with the later date as its floor warns for neither image, and one with the desktop's date warns for the NVIDIA image
  only. 10 fail on the old script ([old-code.txt](old-code.txt)); the one that passes checks that a first `stable` reads no
  dates. With the new script all 19 tests of the job pass ([new-code.txt](new-code.txt)).
- [mutants.txt](mutants.txt): 11 of 11 planted faults caught ([mutate.py](mutate.py)).
- [review.md](review.md): an independent review. It found no way to stop the move, and one overclaim in this file, now fixed.

**Not covered.** A `stable` without the label `io.tgos.version` is treated like no `stable` at all: no dates are read and
nothing is said. Every TGOS image has that label, and the job already said nothing about the signature check of such a `stable`.
When the NVIDIA image then fails its checks, the desktop image's warning was printed for a move that does not happen.

**Not shown.** No run of the job on GitHub: the job moves `stable` for every PC, so it runs only when a version is given to all
PCs. Whether GitHub shows the `::warning::` lines that the tool container prints as annotations was not seen; the date line is in
the log either way.
