# Everyday defaults of the image: the tests and what they catch (E-086)

On 2026-12-15, in a cloud container (no VM, no PC, no GPU, no Wi-Fi adapter), on `dev` at `da185ea` (the keyboard default is already in it) with the changes of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md). The level of everything here is **UNIT**: a test reads the file that goes into the
image, or runs the script with bash. Nothing was started as an image, in Plasma, in Steam or in NetworkManager.

| What | Result | Raw output |
|---|---|---|
| The new tests on this tree: keyboard pop-up 5, `gamemoderun` 15, shader caches and Wi-Fi 9, the PC's name 7 | 36 of 36 pass | [run-output.txt](run-output.txt) |
| The same tests on an image that has none of the new files (the old image) | 35 of 36 fail; the one that passes tests the test file's own model of NetworkManager's rules for the hostname file, not the image | [run-output.txt](run-output.txt) |
| Mutants: a copy of the files with one change each (a value flipped, a key locked, the program not replaced by `exec`, signals ignored, variables exported, another directory or umask, a removed `HOME`, a message that can kill the start, unquoted arguments, a 1 GB cache, an unbounded NVIDIA cache, power saving 3, the wrong section, a hostname mode of `default` or `dhcp`, a file of `/etc` with the same name as ours, a later file) | 21 of 21 make a test fail | [run-output.txt](run-output.txt) |
| `build.sh`'s install loop against a fake base | installs the stand-in as a program (mode 0755) when the base has no `gamemoderun`, and leaves a real one alone with a note | `tests/test_gamemoderun_shim.py` |
| All unit tests (this tree, with `dev` at `da185ea`) | 2161 passed, 50 skipped | run in this container |

An independent reviewer (a separate agent that was told to break the change) read the first four defaults. It found no blocker. It found that eight changes of
the shell script passed the first tests (no `exec`, ignored signals, exported variables, another directory or umask, a removed `HOME`); the tests now catch
them. It also found that the NVIDIA line alone probably does not stop the driver from dropping shaders (now written in the file, the README and the page), a
misquote of Bazzite's page (corrected), a script that could die before the game starts when standard error is a closed pipe (fixed), and that the build
would overwrite a real `gamemoderun` (it now leaves ours out).

A second reviewer read the fifth, the hostname. It found no blocker. It found that the first tests missed two ways of undoing the setting (a file of `/etc` with
the same name, which shadows ours, and a later file; the tests now model NetworkManager's rules and catch both), that the shipped comment said more than the
sources do (softened), and that the fix helps only if the PC has no static hostname. That was then checked on the owner's PC by another thread: `hostnamectl` shows no static
hostname and the journal shows NetworkManager setting the name from DHCP ([note](../../physical/hostname-renaming-2026-12-15.md), PHYSICAL, relayed).

## What is not shown

- That any of the five defaults takes effect on a PC: Plasma Keyboard reads the system file, `environment.d` reaches Steam's games, NetworkManager reads the
  vendor files and the driver turns power saving off, and that the hostname default stops the renaming on the owner's PC (that PC was seen to be renamed by NetworkManager; no image with the fix has run on it). Each item of the page gives a command that checks it on a running TGOS. **[UNTESTED]**, PHYSICAL
  evidence missing.
- Whether the base already ships a Wi-Fi setting that sorts after `90-`, or whether Steam sets its own cache sizes. Not checked: the base's files were not read.
- That the layered `gamemode` package collides with the stand-in.

Rerun: `evidence/fixes/everyday-defaults/run.sh` from the repository's root.
