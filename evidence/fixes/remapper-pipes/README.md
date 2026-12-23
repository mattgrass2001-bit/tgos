# input-remapper's helper of root opens only pipes that belong to the person, and writes no file (E-557; D-277; KI-110)

2026-12-23, for the version after 0.1.10.

## What the base does

input-remapper changes what the keys and buttons of a device type. Its window has to read keyboards and mice, and on TGOS only root may do that ([D-075](../../../docs/decisions.md#d-075)). So the window starts a helper as root, after the administrator's password. The helper trusted two folders that belong to the person.

**The pipes.** The two talk through four pipes in the folder `/tmp/input-remapper-<home folder>`, which the window makes. The helper opened whatever lay at the four paths, and followed links. Any program of the person can put something else there while the password is typed, and `/tmp` is open to other accounts as well. An independent review had
read this in the source on 2026-12-15 ([record](../../input-devices-2026-12-15/README.md), RI-6). Now it was tried with the base's own files:

- A link to a file that only root may change: the helper wrote its lines over the start of the file.
- A pipe of another account: the helper sent it the list of devices. It would send the keys of a keyboard, too, when it is asked for them.

**The names of the keys.** Before the helper reads a mouse or a game controller, it asks the X program `xmodmap` for the names of the keys, and saves them as `xmodmap.json` in the person's settings folder. It followed a link there, too, and wrote over the file behind it.

**The settings.** When input-remapper's service does not run, the window starts it through `pkexec` as well. A service that was started like this saves its settings (`config.json`) in the same folder when it finds none. It looks twice whether the file is there, so this takes a race. It was read in the source and not tried. The service that systemd starts
saves nothing.

## What was done

`image/build/remapper-pipes.py` changes four files of input-remapper in the build:

1. The pipes' folder is now `/run/user/<number>/input-remapper`. systemd makes `/run/user/<number>` for each person who logs in, with the right to enter it for that person alone.
2. The helper makes no pipes and no folder. It finds out what lies at a path without opening it (`O_PATH`), and goes on only with a pipe that belongs to the person. It then opens what it looked at, not the path again, so a link that changes in between makes no difference.
3. What runs as root for a person saves neither the names of the keys nor settings, as the service that systemd starts never did.

The build stops when one of the four files is not the one that was read (input-remapper 2.2.1). The other files of the package are not compared.

`49-tgos-ask-first.rules` now also decides what `pkexec` has root do with `input-remapper-control`. The window needs two commands, to start its helper and its service. Each asks for the administrator's password every time. The others are refused; before, a program that had got the password once could have root run all of them for five minutes (polkit keeps the answer for the process that asked, not for others), and some rename and write files in the
person's settings folder. `sudo input-remapper-control` still does them. The rule is about `input-remapper-control` alone. For any other program, `pkexec` asks for the administrator's password, as before.

## What stays

- The helper accepts every pipe that belongs to the person, not only those of its window. So another program of the same person can talk to it, through the window's pipes or through its own when there is no window, and read any keyboard that way. Only input-remapper can end that, by asking who talks to its helper. So do not leave the window open while
  you type a password.
- The helper ends 15 minutes after it has found its pipes, or up to a minute later when it is reading a device then. Until it finds them it waits, without a limit.
- A program of the person can still keep the window from working, by putting something else in the place of the pipes. The window then says that its helper did not start.
- The service for key maps at the start (`input-remapper.service`) is another part. [D-076](../../../docs/decisions.md#d-076) closed its bus name to accounts outside `wheel`.

## Seen

| What | Level | How |
|---|---|---|
| The window and the helper hear each other; the helper makes nothing; it opens no file, folder, device, socket or link to nothing, and no pipe of another account; a link that is changed after the look; what counts as a service, and that a service saves no settings; the build stops at files that nobody has read | UNIT, with a small class that has the same lines as the base's; 63 tests. The rule for polkit has one more. All 30 planted faults are noticed | `tests/test_remapper_pipes.py`, `tests/test_polkit_check.py` |
| The base's own helper, class `Pipe` and list of keys, with the base's Python, in a layer over the unpacked base 45.20261221, before and after the change. A stand-in takes the place of `xmodmap` | UNIT, in a cloud container | [output](on-the-base.txt), [program](on-the-base.py) |
| A whole PC with this build, commit `d2f63afe`: the real window with its helper; a file of root and another account's pipe in the place of the window's pipes; a file of root in the place of `xmodmap.json`; another command through `pkexec`; the window again. 11 of 11 | VIRTUAL, on a machine of GitHub's with KVM | [output](vm/this-build.txt) |
| The same with the published 0.1.9, as a control: 6 pass, 5 fail, as expected. The helper writes over the file in both ways, the other account's pipe gets the list, `pkexec` does not refuse the other command, and there is no rule of TGOS for it | VIRTUAL, the same | [output](vm/0.1.9.txt) |

**[UNTESTED]** on a PC, with a real keyboard or mouse. Also with a second person on the same PC. Their window should work now, where the old folder belonged to whoever came first, but an account outside `wheel` cannot use input-remapper's service ([D-076](../../../docs/decisions.md#d-076)), and a helper that already runs for the first person may stop the second one's.

## Review

An independent reader, who did not write the change, read the first version and tried to break it. It covered only the pipes. The reader found:

- the second folder, with `xmodmap.json`. It is closed by point 3;
- that the first text promised more than the change does: "only pipes of its own window", "15 minutes at most", and that an update of the package is read before it is taken, where only the changed files are compared. The texts above say what is so;
- that the VM case ended its own connection with `pkill -f`, so that its last checks saw nothing;
- five faults that could be planted without a test noticing. Each has a test now.

A second independent reader read what came after that: the rule for polkit, the point about `xmodmap.json`, and the texts. The base's own polkitd and `pkexec` ran in a layer over the unpacked base. The window's two commands reach polkit as the rule expects them, and nothing was found that stops working. The reader also found:

- the settings that a service started by the window can save. It is closed by point 3;
- that two checks of the VM case would have failed on a healthy system, because polkitd as the base starts it writes no lines of its rules and `pkexec` prints three lines when it refuses, and that three others could have passed for a wrong reason. All are repaired;
- that a `PATH` with `/bin` in front would have had the rule refuse the window. It takes both names of the folder now;
- three more sentences that promised too much.

The change is [prepared for input-remapper](../../../docs/upstream/input-remapper-pipes.md) too, on its current source, where its own tests for these parts pass.
