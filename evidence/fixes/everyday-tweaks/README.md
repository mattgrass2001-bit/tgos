# Opt-in everyday fixes and the check of the game drives: the tests and what they catch (E-110, E-111)

On 2026-12-15, in a cloud container (no VM, no PC, no WirePlumber, no KWin), on `dev` at `8b63552` with the changes of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) (items 6, 10 and 11). The level of everything here is **UNIT**: the helper program
`image/files/usr/libexec/tgos/tgos-tweak` is run with Python in a temporary home folder, and the recipe is run with the real `just` (1.59, from `pip install rust-just`) as an
unprivileged user (`setpriv`, uid 65534). Nothing was started as an image. No sound server or compositor has read the three files.

| What | Result | Raw output |
|---|---|---|
| The new tests on this tree (`tests/test_everyday_tweaks.py`) | 58 of 58 pass | [run-output.txt](run-output.txt) |
| The same tests on an image that has none of the new files (the old image) | 58 of 58 fail | [run-output.txt](run-output.txt) |
| Mutants: a copy of `image/files` with one change each (a value flipped, the setting renamed, inputs left out of the sound rule, the pattern mark missing, a foreign or edited or linked file overwritten or removed, a file with our mark taken for ours, other line ends taken for ours, a pipe or folder read, a text that cannot be decoded taken for an absent file, an error while looking not caught, the whole folder removed with the file, a relative home accepted, a failed removal reported as success, `list` calling a foreign file off, a link above the file written through, the temporary file in another folder or left behind, a parallel removal an error, mode 0600, `on` writing again, a relative `XDG_CONFIG_HOME` accepted, a WirePlumber restart added, files written beside the settings folder, typed words split or expanded by the shell, root allowed, `pkexec` added) | 32 of 32 make a test fail | [run-output.txt](run-output.txt) |
| All unit tests (this tree) | see the pull request; the file alone: 58 passed | run in this container |

An independent reviewer (another agent, told to break the change) found no blocker. It found: a quotation of Bazzite's page that was not on it ("may reduce battery life"; the page says "may negatively affect the battery life of your laptop or handheld"), two KDE bug reports cited for a touchpad that do not mention it, claims stronger than their sources (a Fedora thread that gives a file but no result, a Manjaro thread in which the same timeout did not stop every pop, a January 2026 article that says "will"),
12 mutants that the first 30 tests did not catch, and three real faults of the helper: an unsearchable folder gave a traceback, a file that has our mark in its first line but was edited by somebody (a line added) was taken for ours and `off` removed it with that line, and a link in a folder above the file was written through. All were corrected and each has a test now.
Earlier, two of my own mutants had passed the first tests (a link to a file that holds exactly our text; a relative `XDG_CONFIG_HOME` tested with `off`, which changes nothing either way), and a mutant that wrote below `/etc` wrote two real files into the container's `/etc` when it ran as root; they were removed, and the mutant now writes beside the temporary home folder.

## What the tests check

- Each tweak writes exactly one file at its path (mode 0644), and `off` removes it and leaves no other file. Looking (`status`, `list`) writes nothing.
- What the files say: the WirePlumber settings fragment has the one setting (false), the ALSA rule matches `~alsa_output.*` and `~alsa_input.*` with a timeout of 0 and balanced brackets, the cursor file is one variable.
- The first line of each file is a mark with the way back, and the cost is written in the file and printed when a tweak is turned on.
- `on` twice and `off` twice change nothing the second time.
- A file of the same name that is not exactly our text (another text, a line added, our mark on a later line, other line ends, bytes that are not text, empty), a link (also to a file that holds exactly our text, and also as a folder above the file), a folder and a pipe are never changed or removed: exit status 1, and a pipe does not hang the helper. The settings folder itself may be a link.
- A file of an earlier version is known by its whole text (a table in the helper, empty for now) and is then shown as on, written again by `on` and removed by `off`.
- `off` removes the file and nothing else: not the folder, not the files beside it. A parallel run that removed it first is not an error. A removal that fails (a folder of another owner) exits 1; an unsearchable folder is reported, not a traceback (these two run as another user, with `setpriv`, when the tests run as root).
- The temporary file is made beside the target, so that a temporary folder on another file system (memory, on many PCs) does not break the move; a failed move leaves no temporary file.
- No program is started: stand-ins for `systemctl`, `pkexec`, `sudo`, `loginctl`, `pactl`, `wpctl` and others record a call, and none is called.
- The settings folder is `$XDG_CONFIG_HOME` when it is an absolute path, otherwise `~/.config`; with no home it refuses.
- A failed write leaves no half file. Wrong use is exit status 2 and writes nothing.
- The recipe: refuses root; with hostile words typed (`x; touch FILE`, `$(...)`, backquotes, quotes) it runs nothing and exits with 2; a word with a space or a glob (`sound-*`, with a file of that kind in the folder) is one word, never split or expanded; it lists, turns on and turns off as an unprivileged user.
- `build.sh` parses the helper in its self-checks, and the install loop makes it mode 0755.

## What is not shown

- That WirePlumber 0.5 reads the two fragments as meant, that the setting names and the fragment form fit the WirePlumber of the base (not read; the Fedora thread on this edits the system file and does not say whether it worked), and that the symptoms go
  away: the headset stays in its music profile, the pop after a pause is gone, the cursor stops flickering. Each item of the page has a command that checks it on a running TGOS. **[UNTESTED]**, PHYSICAL evidence missing.
- That the person's own settings folder is read by Plasma's session for `environment.d` the way systemd documents it (it is the same mechanism as Bazzite's own instruction for the cursor).

## The check of the game drives (E-111)

`ujust check-game-drives` (`image/files/usr/libexec/tgos/tgos-game-drives`, items 7, 12 and 13 of [docs/linux-annoyances.md](../../../docs/linux-annoyances.md)). UNIT: the program is run with Python against made-up lists of libraries and mount tables, the
recipe with the real `just`. No Steam list or mount table of a real PC was read.

| What | Result | Raw output |
|---|---|---|
| The new tests (`tests/test_game_drives.py`) | 65 of 65 pass | [run-output.txt](run-output.txt) |
| The same tests on an image without the file | 65 of 65 fail | [run-output.txt](run-output.txt) |
| Mutants (53): a Windows format not recognised (`ntfs3`, `fuseblk`, `exfat`), read-only found only in one of two places, `noexec` ignored, a missing folder passing, links not resolved, a partial name counted as inside a mount, the earlier mount covering the later, escapes in a mount point not read, the older list format ignored, a problem exiting with 0, no Steam a clean bill, little space a problem, the home folder getting the `/var` note, write permission not checked, an unmounted drive not noticed, the Flatpak's list not looked for, one list counted twice, an unreadable table a clean bill, a cut list skipped, a created folder, escapes and comments of the list not read, the recipe's error banner, control characters printed as they are, a byte order mark, deep nesting, `/var` not counted as the system's own drive | 53 of 53 make a test fail | [run-output.txt](run-output.txt) |

What the tests check: both formats of Steam's list, comments, escapes, bare words and cut lists (an error, exit 2, not a guess); the mount table with escaped spaces, optional fields and super options, the longest mount that contains a path by whole names, and a later line covering an earlier one; each Windows
format; clean results for ext4, btrfs, xfs and f2fs; read-only in either place; `noexec` but not `nosuid`; a missing folder; a library behind a link; several libraries and the count; the unmounted-drive test (with a drive of its own mounted there it is quiet, outside the places for drives it is quiet, and a folder that holds `steamapps` gets a note and not a problem); a drive that mounts on first use (the table is read again after the folder is looked at; a drive still `autofs` gets a note);
no permission with the command and its quoting; a layout like Bazzite's (home at `/var/home`, `/mnt` a link to `/var/mnt`, a read-only root, a drive of its own at `/var/mnt/NAME` and one at `/run/media/USER/NAME`) gets no problem, and the same layout with the drive not mounted is found; a list with a byte order mark and Windows line ends; braces nested 5000 deep (an error, not a traceback); control characters in a path (not sent to the terminal); little space as a note; the `/var` note outside the home folder only; no Steam, an unreadable table and wrong use as exit 2; the default places (a link to the same file counts once, the Flatpak's place); that it changes nothing (the tree, mode and times before and after, no stand-in program called, and a Python audit hook that sees no write, rename, removal or started program over runs that reach every branch);
and the recipe (the group, no words, no error banner for exit status 1).

## What is not shown (the check)

- That the messages fit real PCs: no real list or table was read. The test for an unmounted drive was built from how the table looks on Fedora-family systems. `fuseblk` can be NTFS or exFAT, and the message says so. The note about `/var` rests on one news report that does not mention immutable systems (KI-76). The words about NTFS, FAT and exFAT paraphrase Bazzite's FAQ, whose page was read through a tool that does not return the text word for word. **[UNTESTED]**
- That the cures it prints work (`chown`, an `/etc/fstab` entry with `nofail`, adding a drive in Steam's Storage settings).

Rerun: `evidence/fixes/everyday-tweaks/run.sh` from the repository's root.

An independent reviewer (another agent, told to break the check) found no blocker. Its findings, all corrected with a test each: a drive that mounts on first use looked like a plain folder (the table is now read again after the folder is looked at);
a plain folder under `/mnt` on a PC with one drive was a problem (now a note when it holds `steamapps`); an empty list, an empty table or a cut list gave a clean bill (now exit status 2); a library named twice was counted twice; mutants that the first tests did not catch (now 53, all caught); and wording that went beyond Bazzite's FAQ
("can fail to start"), which is now a paraphrase of what the FAQ says. A third forum thread that item 12 cited turned out to be about another fault and was dropped. My own pass before that found three faults (a byte order mark, braces nested 5000 deep, control characters printed as they are).

**Tests that act as another user (added after the first run of the whole suite as root in the lab).** `test_a_file_that_cannot_be_removed_is_an_error_not_a_success` and four others run the helper as user 65534 with `setpriv`. They failed on a PC where the temporary folder, the Python or `just` cannot be read by that user (reproduced here with a root-only `TMPDIR`: 4 failures and the recipe test), and CI never saw it because CI is not root. They now check first that the other user can run the program, and skip with the reason if not (`why_not_as_nobody`). The refused removal is also tested in-process without a second user (`..._for_any_user`), so it runs as root too, and the mutant "a failed removal exits 0" fails both. With a root-only `TMPDIR`: 52 passed, 6 skipped, no failure.
