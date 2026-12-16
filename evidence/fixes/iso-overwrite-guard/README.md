# lab/image-iso.sh: no accidental writes over a released version's outputs

**What happened.** On 2026-12-15, E-206 built a LAB ISO from `dev` at e4595a8. That image still called itself 0.1.8, so
`lab/image-iso.sh` wrote under 0.1.8's names in the lab's image folder. The lab had moved the 0.1.8 LAB-unattended ISO and its
`.sha256` aside first, but the build replaced that ISO's `.osbuild-manifest.json` (its summary is in git,
`evidence/M4/0.1.8/iso/bib-manifest-summary-iso-unattended.txt`) and rewrote `SHA256SUMS` (computed again by hand). The released
installer ISO was not touched ([E-206 record](../clock-onerror/vm-e206/README.md)).

**The change.** `guard_outputs` runs before anything is built. When `release/` holds the installer ISO's checksum of the
image's version (a released version), the run stops if it would write over any of that version's output files in the output
folder: the image, its `.sha256`, its `.osbuild-manifest.json`, the interactive build's `.bib` intermediate, or a
`.FAILED-firmware-check` ISO. It names every such file. `--out DIR` builds into another folder, and `--replace` allows the
overwrite on purpose. A version that is not released yet is not guarded, so a release run that continues from step 3 still
builds its own ISOs again (`release/` gets the checksum only after the tag).

**Tests** (`tests/test_image_iso_guard.py`, UNIT, cloud container): 13 tests run the script's own `guard_outputs` with
stand-ins for `die` and `log`, and read the main flow (the guard is called before the first build, the guarded names are the
build calls' names, `--out` and `--replace` are parsed). All 13 fail on the old script. 12 planted faults, all caught:

```
CAUGHT   released check removed
CAUGHT   released check inverted
CAUGHT   manifest not guarded
CAUGHT   sha256 not guarded
CAUGHT   replace ignored
CAUGHT   always replace
CAUGHT   dangling link missed
CAUGHT   only first name checked
CAUGHT   guard call dropped
CAUGHT   qcow2 name wrong
CAUGHT   stock name wrong
CAUGHT   --out ignored
12 of 12 planted faults caught
```

**Not shown:** a real run of `lab/image-iso.sh` with the guard (it needs the lab, which was paused); `SHA256SUMS` at the end of a
run still lists every image in the output folder, which is right once nothing was written over.
