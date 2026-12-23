# The second review (2026-12-23)

Somebody who did not write the change read it and tried to get a false `met`, with 41 cases of their own. Level: UNIT.

| Finding | Rating | What became of it |
|---|---|---|
| The record counted on a line without `systemd.import_credentials=no`. systemd then takes units from the firmware's strings in the initrd too (KI-146), so the published initrd alone does not say who wrote the record | middle to high | Repaired: such a record proves nothing, and the advice is `ujust tgos-restore-parameters` |
| A record that says "not translated" still ended in `met`: IOMMU groups of an unknown type, a device without a group, devices that could not be read. IO-1 also said that no measurement records the state of the IOMMU, which was false there | middle | Repaired for unknown types and for devices that could not be read: IO-1 is unknown. A device without a group keeps the pass, and IO-1 names it ([D-331](../../docs/decisions.md#d-331), point 6) |
| "has been the stable version since" is false once a newer version is stable | small | "became the stable version on" |
| The test of the published list looked at the desktop entries only | small | It takes every entry |
| The simple view counted the start files among the protections that General mode switches off | small | They are not counted |

What held: ten spellings of the mark, remotely and locally; records that were kept back, moved, doubled or added after the start; an IOMMU that is off; the day of the older versions; `vsyscall=emulate`, read in the
source of 7.3.9 too. No honest PC was found that loses its `met` before its day.
