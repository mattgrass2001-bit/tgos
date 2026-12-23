# After the unlocking a message names a keyboard that came while the PC was locked (E-604, D-303, KI-349)

2026-12-23, for the version after 0.1.10.

## Why

While the PC is locked, new devices wait, except keyboards, mice and hubs ([E-552](../usb-while-locked/README.md)). A person may need a new keyboard to unlock. But a small device can say that it is a keyboard, wait until somebody has unlocked the PC, and type commands then. Nobody would know that it is there.

## What was done

- At the unlocking, `tgos-devices-while-locked` looks at each USB device that was not at the PC while it was unlocked. It counts as a keyboard when the kernel has made an input device with at least one letter key of it. So a device cannot hide by leaving most keys out, and volume keys or mouse buttons do not count.
- The names go into `/run/tgos-devices/keyboards`. A device chooses its own name, so only characters that can be printed are taken, and 40 of them at most.
- `tgos-keyboard-notice` shows the message to the person at the screen, once for each unlocking. It runs when the file changes and at the login.

## Seen

| What | Level | How |
|---|---|---|
| Which devices are named: a new keyboard, two of them, one without a name; not a mouse, a headset, a disk, a keyboard from before, also at another port. The message: once, only for the person at the screen, only within five minutes, and no name can change its form | UNIT, 16 tests. All 32 planted faults are noticed | `tests/test_devices_while_locked.py`, `tests/test_keyboard_notice.py` |
| @@SEEN604@@ |

**[UNTESTED]** on a PC, with a real keyboard, and with a device that types by itself.

## What stays

The limits are in [D-303](../../../docs/decisions.md#d-303). The most important one: the message comes after the unlocking, so a device that types in the first moment is faster.
