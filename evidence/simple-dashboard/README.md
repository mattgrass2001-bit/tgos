# The dashboard's simple view (E-630, E-631)

What the TGOS Security Dashboard shows first in the version after 0.1.10, and how we checked that it hides terms and no problem.
Decisions: [D-325](../../docs/decisions.md#d-325), and [D-326](../../docs/decisions.md#d-326) for the shorter and more casual words. Code: [`simple.py`](../../src/tgos/dashboard/simple.py) (the words) and [`app.py`](../../src/tgos/dashboard/app.py) (the window).

**Level: UNIT.** The statuses were made by TGOS's real policy engine: from captures of lab VMs (`tests/fixtures`), from the event logs of TGOS 0.1.8 in `tests/vectors`, and from start options that were changed on purpose. The
pictures were drawn with real GTK 4.14.5 and libadwaita 1.5 in a container, without a desktop. TGOS has GTK 4.24. The window was seen on the KDE desktop of a virtual PC ([before](../start-without-warnings/dashboard-before.png) and [after](../start-without-warnings/dashboard-after.png) the warnings went, VIRTUAL, E-750, E-752). Nobody has used it there yet, and it was not on a real PC **[UNTESTED]**.

## Pictures

| | Simple, what everybody sees first | Advanced, one click away |
|---|---|---|
| Everything in order, with the newest TGOS | [light](met-simple.png) | [light](met-advanced.png) |
| The same PC when no newer TGOS came for a month | [light](met-late-simple.png) | |
| Secure Boot and the memory protection (IOMMU) are off | [light](not-met-simple.png), [dark](not-met-simple-dark.png) | [light](not-met-advanced.png) |
| General mode | [light](general-simple.png) | |
| The page Games | [light](games-simple.png) | |

In these pictures the PC is made up. The first row is a PC whose TGOS is as new as the code (E-751): nothing is a warning, and one grey line says that newer fixes for the kernel are out. The made-up status has no data about the kind of the security chip, the board and the certificates, so three cards of the Advanced picture say "Not reported", which they don't on such a PC. Until 2026-12-24 that picture showed a PC with TGOS 0.1.8's record of its start, which does not hold what K-11 to K-14 read, and with
0.1.8's old kernel and boot loader. So it showed four notes that a PC with the newest version normally does not have (the one about the boot loader goes with the second start after an update). That state is still in [examples.md](examples.md). The other pictures are from 2026-12-23.
The container's GTK does not colour icons outside a theme folder, so they were moved into one for the pictures; on TGOS they are coloured without that ([pictures of 0.1.10](../dashboard/screens/tgos-0.1.10-protected/)).

## The words

- [examples.md](examples.md): all that the page says for more than twenty states of a PC, from "met" to "not checked yet".
- [sentences.md](sentences.md): every advice and warning of the policy engine, and the plain words that stand for it.

Tests compare both files with what the code writes.

## What was checked

- **Nothing is hidden.** [`tests/test_dashboard_simple.py`](../../tests/test_dashboard_simple.py) builds the page for the captures of lab VMs, for 32 states of a PC that the real policy engine judged, for every check gone wrong
  alone in five ways, and for every pair of the counted checks. Each time it compares the page with the checks and the verdict: the page is not milder, and every failed or unclear check is named or counted. Every advice keeps its commands and
  the warning about Windows' BitLocker recovery key.
- **Nothing gets lost on the way to the screen.** [`tests/test_dashboard_window.py`](../../tests/test_dashboard_window.py) compares what the window draws, with a stand-in for GTK, with what the page has to say: the sign, the colour, the
  words, the button.
- **The tests notice mistakes.** We planted 174 mistakes in the code, one at a time, such as a failed check that is left out or a green headline for a PC that fails. A test noticed each one.
- **Reviews.** Three rounds with fresh reviewers looked for a problem that the page hides or an advice that harms. The first found 40 points, the second 29, and the third, which read only the last repairs, 11; all are repaired or answered. The worst of the first round: the advice about an unknown
  Secure Boot key could make a player delete the key that TGOS needs to start. The worst of the second: when the record of the start did not match the security chip, the page said that the PC had not started in Protected Gaming Mode, which was not
  true. The worst of the third: when an update of the firmware forbids the restart into another mode, the page told the player to restart the PC.
- **The unit tests of the whole project** passed before the third round's repairs: 13,889 passed, 294 were skipped, none failed. After them we ran the tests of the dashboard, the updates, the modes, the game list and `tgos why` again, and all passed.

### The shorter and more casual words (E-631)

- **The words stay short.** One test reads the texts in the code and names each long form ("it is", "does not") that a player would see. Another keeps the top of the page at four sentences and 260 characters for every state of a PC.
- **Reviews.** Three fresh reviewers read every changed sentence beside the old one: 57 points. Two more read the repaired words: 24 points. All are repaired. A third review read only the words about the day from which an old boot loader is refused ([D-332](../../docs/decisions.md#d-332)): 7 points, six repaired. The seventh stays: the day begins in UTC, so in America it begins some hours before the calendar on the wall says so. The worst of the first round: a shorter sentence said that games refuse a PC for
  something that only TGOS asks for. The worst of the second: a result from before the last restart, in General mode, was told as if it held now.
- **Planted mistakes.** Of 111 in the new words, the tests noticed 87 at once. For 23 we added or sharpened a test, and one changed nothing, because it was in a line without use. That line is gone.
- **The unit tests of the whole project** after the second round's repairs: 16,904 passed, 345 were skipped, and one failed because it looked for the old words. We corrected it and ran it again with the tests of the dashboard, and all passed.
- **Not shown:** the new words on a real TGOS desktop, or read by a player who doesn't know the project **[UNTESTED]**.

## What this does not show

- The window on the KDE desktop of a real PC, in the hands of a player, or with a screen reader that speaks **[UNTESTED]**.
- Whether a person who has never used Linux understands every line. The texts were read by reviewers, not tried with players.
- The steps themselves. Most were tried before, each with its own record: the blue screen and the removal of a key in [install-and-recovery.md](../../docs/install-and-recovery.md#7-recovery), for example. The command that names a
  driver without a signature (`grep -l E /sys/module/*/taint`) was not run on a PC with such a driver, and the blue screen after `sudo mokutil --enable-validation` was not seen: its words come from shim's source **[UNTESTED]**.
