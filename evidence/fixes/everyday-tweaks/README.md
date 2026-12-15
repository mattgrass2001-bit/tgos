# Opt-in everyday fixes, `ujust tgos-tweaks`: the tests and what they catch (E-110)

On 2026-12-15, in a cloud container (no VM, no PC, no WirePlumber, no KWin), on `dev` at `8b63552` with the changes of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) (items 6, 10 and 11). The level of everything here is **UNIT**: the helper program
`image/files/usr/libexec/tgos/tgos-tweak` is run with Python in a temporary home folder, and the recipe is run with the real `just` (1.59, from `pip install rust-just`) as an
unprivileged user (`setpriv`, uid 65534). Nothing was started as an image. No sound server or compositor has read the three files.

| What | Result | Raw output |
|---|---|---|
| The new tests on this tree (`tests/test_everyday_tweaks.py`) | 30 of 30 pass | [run-output.txt](run-output.txt) |
| The same tests on an image that has none of the new files (the old image) | 30 of 30 fail | [run-output.txt](run-output.txt) |
| Mutants: a copy of `image/files` with one change each (a value flipped, the setting renamed, inputs left out of the sound rule, the pattern mark missing, the mark line missing, a foreign file overwritten or removed, a link followed, mode 0600, `on` writing again, `off` of an absent file an error, a relative `XDG_CONFIG_HOME` accepted, a WirePlumber restart added, files written beside the settings folder, typed words reaching the shell, root allowed, `pkexec` added) | 18 of 18 make a test fail | [run-output.txt](run-output.txt) |
| All unit tests (this tree) | 2191 passed, 50 skipped | run in this container |

Two mutants passed the first tests, and the tests were made stricter: a link was first caught only because its target held another text (a link to a file with exactly our text is now tested, which a settings manager can make), and a relative
`XDG_CONFIG_HOME` was tested with `off`, which changes nothing either way (it is now tested with `on`, from another working directory). A mutant that wrote below `/etc` wrote two real files into the container's `/etc` when it ran as root. They were removed, and
the mutant now writes beside the temporary home folder.

## What the tests check

- Each tweak writes exactly one file at its path (mode 0644), and `off` removes it and leaves no other file. Looking (`status`, `list`) writes nothing.
- What the files say: the WirePlumber settings fragment has the one setting (false), the ALSA rule matches `~alsa_output.*` and `~alsa_input.*` with a timeout of 0 and balanced brackets, the cursor file is one variable.
- The first line of each file is a mark with the way back, and the cost is written in the file and printed when a tweak is turned on.
- `on` twice and `off` twice change nothing the second time.
- A file of the same name that the helper did not write, and a link (also to a file that holds exactly our text), is never changed or removed: exit status 1.
- A file of an older version (it has the mark but another text) is shown as on, written again by `on` and removed by `off`.
- No program is started: stand-ins for `systemctl`, `pkexec`, `sudo`, `loginctl`, `pactl`, `wpctl` and others record a call, and none is called.
- The settings folder is `$XDG_CONFIG_HOME` when it is an absolute path, otherwise `~/.config`; with no home it refuses.
- A failed write leaves no half file. Wrong use is exit status 2 and writes nothing.
- The recipe: refuses root; with hostile words typed (`x; touch FILE`, `$(...)`, backquotes, quotes) it runs nothing and exits with 2; it lists, turns on and turns off as an unprivileged user.
- `build.sh` parses the helper in its self-checks, and the install loop makes it mode 0755.

## What is not shown

- That WirePlumber 0.5 reads the two fragments as meant, that the setting names and the fragment form fit the WirePlumber of the base (not read; the Fedora thread on this edits the system file and does not say whether it worked), and that the symptoms go
  away: the headset stays in its music profile, the pop after a pause is gone, the cursor stops flickering. Each item of the page has a command that checks it on a running TGOS. **[UNTESTED]**, PHYSICAL evidence missing.
- That the person's own settings folder is read by Plasma's session for `environment.d` the way systemd documents it (it is the same mechanism as Bazzite's own instruction for the cursor).

Rerun: `evidence/fixes/everyday-tweaks/run.sh` from the repository's root.
