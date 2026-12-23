# The dashboard's simple view (E-630)

What the TGOS Security Dashboard shows first in the version after 0.1.10, and how we checked that it hides terms and no problem.
Decision: [D-325](../../docs/decisions.md#d-325). Code: [`simple.py`](../../src/tgos/dashboard/simple.py) (the words) and [`app.py`](../../src/tgos/dashboard/app.py) (the window).

**Level: UNIT.** The statuses were made by TGOS's real policy engine: from captures of lab VMs (`tests/fixtures`), from the event logs of TGOS 0.1.8 in `tests/vectors`, and from start options that were changed on purpose. The
pictures were drawn with real GTK 4.14.5 and libadwaita 1.5 in a container, without a desktop. TGOS has GTK 4.24. Nobody has used the window on a KDE desktop yet **[UNTESTED]**.

## Pictures

| | Simple, what everybody sees first | Advanced, one click away |
|---|---|---|
| Everything in order | [light](met-simple.png) | [light](met-advanced.png) |
| Secure Boot and the memory protection (IOMMU) are off | [light](not-met-simple.png), [dark](not-met-simple-dark.png) | [light](not-met-advanced.png) |
| General mode | [light](general-simple.png) | |
| The page Games | [light](games-simple.png) | |

In these pictures the result comes from a file with a made-up PC. Two lines under "Good to know" (K-12 and K-13) are there because that PC has no list of its kernel modules and no record of its settings.
The container's GTK does not colour icons outside a theme folder, so they were moved into one for the pictures; on TGOS they are coloured without that ([0.1.10](../dashboard/screens/)).

All texts for fourteen states of a PC, from "met" to "not checked yet", are in [examples.md](examples.md). A test compares that file with what the code writes.

## What was checked

PLACEHOLDER
