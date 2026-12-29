# Hand-off: icons for drives on the desktop, and erasing them

Paused on 2026-12-29. Nothing on this branch is in a build yet. The clearer list of drives in Files is on `dev` since `e35ec45e`, and does not need this branch.

## What is here

| Part | State |
|---|---|
| Icons on the desktop, Open and Eject (`tgos-drives`) | Written, 146 unit tests pass. Two reviews; every fault that they found is repaired. Nobody has reviewed the last repairs yet |
| "Erase…" (`tgos-drives erase`, the entry in Files) | The same. No review found a way in which it erases something that nobody confirmed. It stays out of `dev` until a further review of the repairs |
| 17 small faults of the list in Files (record E-946: NB-07, 20 to 26, 39, 40, 48, 57, 59, 60, 61, 68, 69) | Repaired in `tgos-drive-names`, the udev rule and the patches of `places` and `style`. The helper has unit tests (40 pass). Both compiled parts build. **The changed list has not been looked at in a session yet** |

Left on purpose: NB-58 (Windows names partitions in its own language, so such a name can't be told from a person's), the line for an encrypted partition with LVM inside (NB-69), and the wait for KDE's wallet (NB-19: a line for the help page is still to be written).

## What was run

- `tgos-drives` against the real udisks 2.12, on loop disks in a container: 59 checks. After the last repairs only the groups with changes ran again (11 checks, 0 failed).
- `tests/test_drive_names.py` and `tests/test_drives_on_the_desktop.py`. **Not run on this state:** the whole suite.

## What is left

1. Unit tests in `tests/test_drives_on_the_desktop.py` for the last changes: the name of what is in an encrypted drive, one Btrfs on two drives with nothing mounted (always the first), the second half of the system on a USB drive (no icon, refused).
2. Look at the list in a session with the new drives of `evidence/clear-drives/tools/udisks.py`: two equal drives, an encrypted one, a wrong password, large letters, Home on another drive, a stick in the folder of the last one.
3. The windows of `small-window` in GTK: a held Return presses one button.
4. Documents: the comment in `tgos-drives.service`, `evidence/clear-drives/README.md` (counts, what ran against the real udisks), the rows E-1129 and a new one in `DEVELOPMENT.md`, D-591, D-592, KI-744, the new windows on the help page.
5. The case `drives-that-come-and-go` on a whole VM, then the pull request into `dev`. The icons can go without "Erase…": leave out `places/patches/0002-erase.patch`, the action `erase` of `org.tgos.drives.desktop`, and the offers of it in `tgos-drives`.

Delete this file in the pull request.
