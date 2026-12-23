# input-remapper's helper of root opens only pipes of its own window (E-557; D-277; KI-110)

2026-12-23, for the version after 0.1.10.

## What the base does

input-remapper changes what the keys and buttons of a device type. Its window has to read keyboards and mice, and on TGOS only root may do that ([D-075](../../../docs/decisions.md#d-075)). So the window starts a helper as root, after the administrator's password. The helper stays for 15 minutes at most.

The two talk through four pipes in the folder `/tmp/input-remapper-<home folder>`. The window makes them. The helper opened whatever lay at the four paths, and followed links. The folder belongs to the person, so any program of that person can put something else there while the password is typed, and `/tmp` is open to other accounts
as well. An independent review had read this in the source on 2026-12-15 ([record](../../input-devices-2026-12-15/README.md), RI-6). Now it was tried with the base's own files:

- A link to a file that only root may change: the helper wrote its lines over the start of the file.
- A pipe of another account: the helper sent it the list of devices. It would send the keys of a keyboard, too, when it is asked for them.

## What was done

`image/build/remapper-pipes.py` changes two files of input-remapper in the build:

1. The folder is now `/run/user/<number>/input-remapper`. systemd makes `/run/user/<number>` for each person who logs in, with the right to enter it for that person alone.
2. The helper makes no pipes and no folder. It finds out what lies at a path without opening it (`O_PATH`), and goes on only with a pipe that belongs to the person. It then opens what it looked at, not the path again, so a link that changes in between makes no difference.

The build stops when one of the two files is not the one that was read (input-remapper 2.2.1).

## What stays

- Another program of the same person can use the window's own pipes while the window is open, and read any keyboard that way. Only input-remapper can end that, by asking who talks to its helper. So do not leave the window open while you type a password.
- A program can still keep the window from working, by putting something else there. The window then says that its helper did not start.
- The service for key maps at the start (`input-remapper.service`) is another part. [D-076](../../../docs/decisions.md#d-076) closed its bus name to accounts outside `wheel`.

## Seen

| What | Level | How |
|---|---|---|
| The window and the helper hear each other; the helper makes nothing; it opens no file, folder, device or link to nothing, and no pipe of another account; a link that is changed after the look; the build stops at files that nobody has read | UNIT, with a small class that has the same lines as the base's; 45 tests. All 16 planted faults are noticed | `tests/test_remapper_pipes.py` |
| The base's own helper and class `Pipe`, with the base's Python, in a layer over the unpacked base 45.20261221, before and after the change | UNIT, in a cloud container | [output](on-the-base.txt), [program](on-the-base.py) |
| @@SEEN557@@ | | |

**[UNTESTED]** on a PC, with a real keyboard, and with a second person on the same PC.

The change is [prepared for input-remapper](../../../docs/upstream/input-remapper-pipes.md) too, on its current source, where its own tests for these parts pass.
