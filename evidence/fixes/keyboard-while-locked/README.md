# After the unlocking a message names a keyboard that came while the PC was locked (E-604, D-303, KI-349)

2026-12-23, for the version after 0.1.10.

## Why

While the PC is locked, new devices wait, except keyboards, mice and hubs ([E-552](../usb-while-locked/README.md)). A person may need a new keyboard to unlock. But a small device can say that it is a keyboard, wait until somebody has unlocked the PC, and type commands then. Nobody would know that it is there.

## What was done

- At the unlocking, `tgos-devices-while-locked` looks at each USB device that was not at the PC while it was unlocked. It counts as a keyboard when the kernel has made an input device of it with at least one key for text: a letter, a digit or a sign. Volume keys and mouse buttons do not count. A HID device that has no driver yet at this moment counts too, because nobody knows what it can do.
- The names go into `/run/tgos-devices/keyboards`. A device chooses its own name, so only characters that can be printed are taken, and 40 of them at most. The message shows three names and the number of the rest.
- An error in this part is written into the journal. It never keeps the waiting devices out.
- `tgos-keyboard-notice` shows the message to the person at the screen, once for each unlocking. It runs when the file changes and at the login.

## Seen

| What | Level | How |
|---|---|---|
| Which devices are named: a new keyboard, two of them, one without a name; not a mouse, a headset, a disk, a keyboard from before, also at another port. The message: once, only for the person at the screen, only within five minutes, and no name can change its form | UNIT, 30 tests. All 42 planted faults are noticed | `tests/test_devices_while_locked.py`, `tests/test_keyboard_notice.py` |
| The case `a-keyboard-at-a-locked-pc-is-named-after-the-unlocking` with the whole image: a keyboard is plugged in while the screen is locked; nothing is said then; after the unlocking the message names it, once; the PC's own keyboard at another port is not named. The case of E-552 passes as before, 42 of 42 | VIRTUAL, on GitHub's machines with KVM: 10 of 10. The published 0.1.9 fails exactly the check for the message | [this build](vm/this-build.txt), [0.1.9](vm/0.1.9.txt) |

**[UNTESTED]** on a PC, with a real keyboard, and with a device that types by itself.

## Review

A reader who had not written the change ran the program with the base's own `notify-send`. A backslash in a device's name was read as the beginning of another sign, so a device could have changed the message or prevented it. The reader also found that the VM case would have passed on a build that names every device, that the path unit made a circle in the order of the start, and that a
keyboard without a driver was never named. All of it is repaired. Two sentences that promised too much are corrected.

## What stays

The limits are in [D-303](../../../docs/decisions.md#d-303). The most important one: the message comes after the unlocking, so a device that types in the first moment is faster.
