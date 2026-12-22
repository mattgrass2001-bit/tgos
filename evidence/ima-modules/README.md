# E-373: IMA's module entries against the release's own modules (research; UNIT on VIRTUAL recordings)

In a cloud container on `dev` at `c0e5c10`, 2026-12-22. The question, the reading and the proposal are in
[research/ima-module-attestation.md](../../research/ima-module-attestation.md); the decision is
[D-133](../../docs/decisions.md#d-133). Its list and check K-12 were built in E-374: [e374/README.md](e374/README.md); the protected entry's `ima_policy=critical_data` in E-375: [e375/README.md](e375/README.md); the withdrawal of single modules ([D-134](../../docs/decisions.md#d-134)) in E-376: [e376/README.md](e376/README.md).

## What was done

- Three published images were streamed from the registry, every layer's digest checked, and every module file under
  `usr/lib/modules/` hashed: the file's SHA-256 and, for compressed files, the unpacked module's
  ([tools/modules_scan.py](tools/modules_scan.py)).
- The four TGOS IMA lists in `tests/vectors/` (recorded in lab VMs with a software TPM, VIRTUAL) were matched with them
  by digest ([tools/vector_match.py](tools/vector_match.py), result [vector-match.txt](vector-match.txt)).
- Linux v7.3's IMA, module loader and initramfs code was read for what is recorded and what is not
  ([sources.md](sources.md)).

## Results

- 0.1.8 protected and General: each of the 102 entries after `boot_aggregate` is the SHA-256 of a module file of 0.1.8's
  `tgos` image; the compressed `.ko.xz` modules are recorded with the compressed file's digest.
- The dev build's protected and General lists (7.3.5 kernel): each of the 102 entries is a module file of 0.1.7's image.
- Nothing matches across kernels: 0.1.7's and 0.1.8's module files share no digest.
- No entry is anything but a module read: no firmware, no critical data, no `init_module`.
- A reference list for 0.1.8's two images would hold 5,179 digests (about 340 KB as text).

## Not shown

- A boot with `ima_policy=critical_data`; a module loaded with `init_module()`; whether any module loads before IMA
  starts (`/proc/modules` against the list); a PC; the `tgos-nvidia` image's boots. These are the next lab case.
- The OGC patches to 7.3.6 were not compared with v7.3's IMA code.

The scan's output files (one JSON line per module, about 1 MB per image) are not kept here: the tool remakes them from
the pinned digests above.
