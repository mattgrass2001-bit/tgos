# systemd-oomd may end apps, and no part of the desktop (KI-561, D-476, E-951)

**The fault.** `systemd-oomd` watches how long programs stand still because the memory is short. The base has Fedora's defaults: for each slice of a person's session, and for the session as a whole, it ends one program when all of them there stood still for more than
80 % of 20 seconds (`/usr/lib/systemd/user/slice.d/10-oomd-per-slice-defaults.conf`). It chooses the control group whose memory the kernel scans most, and doesn't look at the score that TGOS gives a game and the desktop ([D-280](../../../docs/decisions.md#d-280)). `session.slice`
holds KDE's window manager, the panel and the sound. When one of these is chosen, whoever took the memory still has it, and with the window manager the whole session ends.

**The change.** Three small drop-ins, `50-tgos-memory.conf` for `-.slice`, `session.slice` and `background.slice` of a person's session, with `ManagedOOMMemoryPressure=auto`. `systemd-oomd` then watches a person's apps (`app.slice`) and nothing else of the session. What takes the memory is there:
the browser, the launcher, the game itself.

## In a virtual PC (VIRTUAL, E-951)

[`vm/`](vm/) has the scenario and the output. A small VM (4 GiB of memory, 2 GiB of zram) with the base's kernel 7.3.9 and its systemd 262.2, started as a real system: `systemd-oomd` with its own times, and a real session of a person. The desktop's programs, the game and the other app are
stand-ins that keep using their memory, with the slices and restart rules of the base's own units. The shortage is made: a limit of 1000 MB for the whole session, which needs twice that. Six rounds with each image, in turns: the game fills the memory by itself, or another app does beside a game that
leaves room.

| | Base ([`base.txt`](vm/base.txt)) | With the three drop-ins ([`only-apps.txt`](vm/only-apps.txt)) |
|---|---|---|
| Watched | the session, `app.slice`, `background.slice`, `session.slice` | `app.slice` |
| The game fills the memory, 3 rounds | the game ended after 42 to 44 s, the desktop as before | the game ended after 43 to 48 s, the desktop as before |
| Another app fills it, 3 rounds | the window manager ended in all three, the panel in two; the app after 66 to 141 s | the app ended after 45 to 49 s, the game and the desktop as before |

## What we tried first, and why it was wrong

`ManagedOOMPreference=avoid` for Steam's games, Steam and the window manager, so that `systemd-oomd` takes them last, and `omit` for TGOS's own programs. The marks were where they belong. But when the game itself filled the memory, `systemd-oomd` ended everything else before it:
in 425 seconds the panel three times, KDE's session program, the program that asks for the administrator's password, the sound and others, 13 ends altogether, and the game was still there
([`marks-game-fills.txt`](vm/marks-game-fills.txt); in its first round, without the mark, the game ended after 51 seconds and nothing else). Programs of the desktop start again by themselves, use some memory again and stand in the row before the game again.

## What was read (THEORETICAL), systemd 262

- A drop-in for one slice (`session.slice.d`) counts after the one for all slices (`slice.d`), whatever their names are. `-.slice` in a person's systemd is the whole session, `user@1000.service` for the PC's systemd.
- After a `daemon-reload`, which Plasma's start does, `systemd-oomd` watches the session as a whole too. The same is in a [reading on the development PC](../../physical/ki77-2026-12-16/README.md) (`memory/settings.txt`).
- `systemd-oomd` ends one control group and then waits 15 seconds or more. Its line in the journal begins with `Marked`.

## In a whole TGOS

The lab's case `a-long-shortage-ends-an-app-and-not-the-desktop` does the same two rounds with KDE's own desktop. RESULT-PENDING

## Limits

- **A program of the desktop that fills the memory by itself is left to the kernel**, which ends the largest one when nothing is left. Until then the PC can stand still. For KWin and the panel the kernel's choice has their scores ([D-280](../../../docs/decisions.md#d-280)).
- A game that fills the memory by itself ends, as before. Nothing else can help there.
- When several apps are open, `systemd-oomd` chooses the one that the kernel scans most, which is not always the one that grows. A game that leaves room is out of the swap and has little to scan; in the rounds here it was never chosen.
- A small app in `app.slice` can be chosen before the one that fills the memory: in a [trial of the lab's case in the small VM](vm/lab-case-trial.txt) a calendar helper and `tgos-stay-awake` were, and then the game. TGOS's own programs start again by themselves.
- The picture still stands still for 20 seconds and more before `systemd-oomd` acts.
- KDE's notice about an app that was ended for lack of memory doesn't come for Steam and its games, whose units go on (`OOMPolicy=continue`).
