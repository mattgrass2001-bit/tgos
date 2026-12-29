# systemd-oomd may end apps, and no part of the desktop (KI-561, KI-567, D-476, E-951, E-952)

**In short.** In a long shortage of memory `systemd-oomd` could end KDE's window manager in place of the app that fills the memory. Three drop-ins let it choose apps only. On a PC it ends nobody at present, neither with them nor without: the base's SELinux policy refuses it.
So the drop-ins count from the day on which Fedora repairs that policy.

**The fault.** `systemd-oomd` watches how long programs stand still because the memory is short. The base has Fedora's defaults: for each slice of a person's session, and for the session as a whole, it ends one program when all of them there stood still for more than
80 % of 20 seconds (`/usr/lib/systemd/user/slice.d/10-oomd-per-slice-defaults.conf`). It chooses the control group whose memory the kernel scans most, and doesn't look at the score that TGOS gives a game and the desktop ([D-280](../../../docs/decisions.md#d-280)). `session.slice`
holds KDE's window manager, the panel and the sound. When one of these is chosen, whoever took the memory still has it, and with the window manager the whole session ends.

**The change.** Three small drop-ins, `20-tgos-memory.conf` for `-.slice`, `session.slice` and `background.slice` of a person's session, with `ManagedOOMMemoryPressure=auto`. `systemd-oomd` then watches a person's apps (`app.slice`) and nothing else of the session. What takes the memory is there:
the browser, the launcher, the game itself.

## In a virtual PC (VIRTUAL, E-951)

[`vm/`](vm/) has the scenario and the output. A small VM (4 GiB of memory, 2 GiB of zram) with the base's kernel 7.3.9 and its systemd 262.2, started as a real system: `systemd-oomd` with its own times, and a real session of a person. The desktop's programs, the game and the other app are
stand-ins that keep using their memory, with the slices and restart rules of the base's own units. **SELinux was off** (`selinux=0`), which hid what the next section shows. The shortage is made: a limit of 1000 MB for the whole session, which needs twice that. Six rounds with each image, in turns: the game fills the memory by itself, or another app does beside a game that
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

- systemd sorts the drop-ins of a slice by file name, whichever folder they are in. So `20-tgos-memory.conf` in `session.slice.d` counts after the base's `10-oomd-per-slice-defaults.conf` in `slice.d`, and before what a person sets with `systemctl --user set-property` (`50-ManagedOOMMemoryPressure.conf`). Until 2026-12-29 its name was `50-tgos-memory.conf`, as in the runs on this page, and it overruled such a setting. `-.slice` in a person's systemd is the whole session, `user@1000.service` for the PC's systemd.
- After a `daemon-reload`, which Plasma's start does, `systemd-oomd` watches the session as a whole too. The same is in a [reading on the development PC](../../physical/ki77-2026-12-16/README.md) (`memory/settings.txt`).
- `systemd-oomd` ends one control group and then waits 15 seconds or more. Its line in the journal begins with `Marked`.

## Why it ends nobody on a PC (KI-567, E-952)

**A whole TGOS (VIRTUAL).** The lab's case `a-long-shortage-ends-an-app-and-not-the-desktop` made the same two rounds with KDE's own desktop (GitHub's run 51686455803, [`selinux/lab-run-51686455803.txt`](selinux/lab-run-51686455803.txt)). `systemd-oomd` chose the app that filled the memory 8 times, beside some small
ones, and the game 20 times. Neither was ended. Each part of the desktop was as before in both rounds.

**Read in systemd 262 (THEORETICAL).** To end a control group it writes to the group's file `cgroup.kill`. When that is refused it doesn't try another way, and says so only at the log level `debug`. The file belongs to the person, and `systemd-oomd` runs under an account of its own. So it needs the capability
`CAP_DAC_OVERRIDE`, which its unit gives it.

**The base's policy**, asked with the base's own `checkpolicy` ([`selinux/ask-policy.sh`](selinux/ask-policy.sh), [`selinux/policy.txt`](selinux/policy.txt)): `systemd_oomd_t` may read a control group's files and not write to them, and of the capabilities it has `kill` and not `dac_override`. The policy is Fedora's, and
[Fedora has a report about it](https://github.com/fedora-selinux/selinux-policy/issues/3486).

**The small VM again, with the base's policy and labels (VIRTUAL, [`selinux/small-vm.txt`](selinux/small-vm.txt)).** The commands are those of the lab's case, with `systemd-oomd` at the log level `debug`. The image got the base's `/etc/selinux` and its labels from the base's own `setfiles`; the person's session runs as
`unconfined_t` and `systemd-oomd` as `systemd_oomd_t`, as on a PC; `setenforce` switches between the rounds.

| SELinux | Who fills the memory | What happened |
|---|---|---|
| on | an app | chosen 4 times in 80 s, each time `Failed to kill cgroup ... Permission denied`; it went on |
| only writes down | an app | ended after about 35 s; the game went on |
| only writes down | the game | ended after about 31 s |

The desktop's stand-ins were as before in all three. In an earlier run, which didn't stop after some refusals, the app was still there after 480 s with SELinux on, and `app.slice` stood still for 91 % of the time.

**The case now** runs the first round with SELinux as the image has it: the app is ended, or the refusal is on record. In the next two SELinux writes down and refuses nothing, as after a repair of the policy. On a whole TGOS with KDE (GitHub's run 52410131432, [`selinux/lab-run-52410131432.txt`](selinux/lab-run-52410131432.txt), 8 checks, 0 failed):

| SELinux | Who fills the memory | What happened |
|---|---|---|
| on | an app | chosen 3 times, each time `Permission denied`; it went on, and so did the game |
| only writes down | an app | ended; the game went on |
| only writes down | the game | ended |

KWin, the panel, the sound and five more parts of KDE's own desktop had the same process after each round, and no restart.

## Limits

- **On a PC as it is today nothing here changes anything**, because `systemd-oomd` ends nobody (KI-567). TGOS adds no rules to the base's SELinux policy (D-090).
- **A program of the desktop that fills the memory by itself is left to the kernel**, which ends the largest one when nothing is left. Until then the PC can stand still. For KWin and the panel the kernel's choice has their scores ([D-280](../../../docs/decisions.md#d-280)).
- A game that fills the memory by itself would end, as without the drop-ins. Nothing else can help there.
- When several apps are open, `systemd-oomd` chooses the one that the kernel scans most, which is not always the one that grows. A game that leaves room is out of the swap and has little to scan; in the rounds here it was never chosen.
- A small app in `app.slice` can be chosen before the one that fills the memory: in a [trial of the lab's case in the small VM](vm/lab-case-trial.txt) a calendar helper and `tgos-stay-awake` were, and then the game. TGOS's own programs start again by themselves.
- Some small helpers of the desktop are in `app.slice` too and can be chosen, as in the base: the password store, `ssh-agent`, KDE's service for network drives, and Bazzite's boost for the graphics card's memory, which stays away until the next login. KDE's file indexer is in `background.slice`: when it stands still at its own limit nobody ends it anymore.
- The picture still stands still for 20 seconds and more before `systemd-oomd` acts.
- It acts only when all apps together stand still for 80 % of the time. Beside a game that is out of the swap and keeps a processor busy, that may not be reached: in one try in the small VM `app.slice` stood still for 56 to 62 %, and nobody was chosen.
- KDE's notice about an app that was ended for lack of memory doesn't come for Steam and its games, whose units go on (`OOMPolicy=continue`).
