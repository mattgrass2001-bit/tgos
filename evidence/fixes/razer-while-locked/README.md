# A Razer keyboard that is plugged in while the PC is locked keeps typing (E-921; D-471; KI-551)

2026-12-24, for version 0.9. Case PG-02 of the seventh round of the search for edge cases. No released version has the fault.

## What was wrong

From version 0.9 on a keyboard or mouse that is plugged in while the PC is locked gets the kernel's plain driver, and the driver for its model only after the unlocking ([record](../usb-while-locked/README.md)). The kernel has a switch for that, `ignore_special_drivers`.

For about 230 keyboards, mice and other devices by Razer the base has a rule of openrazer's. It starts the program `razer_mount` for each device that comes. The program takes the device away from the plain driver and gives it to openrazer's (`razerkbd`, `razermouse`). While the switch is on, the
kernel refuses the second step. Then the device had no driver at all and typed nothing: a Razer keyboard that somebody plugged in to unlock the PC was dead. So was a Razer device of the PC's own that came back after a sleep or from a KVM switch, when another new keyboard or mouse had come
during the same lock. A keyboard that stayed plugged in was never touched.

## The repair

Two layers, and each is enough by itself for these devices:

1. **`tgos-devices-while-locked` gives a keyboard or mouse without a driver its plain one back** while the switch is on. It does so once for each device, or such a rule and the program could do and undo it without end. What the administrator had switched off before the locking stays off. This also covers a rule or program that nobody here has read, such
   as an openrazer that a person installs.
2. **The build changes `razer_mount`** (`image/build/quiet-start.py`): it ends at once while the switch is on. So the device is not taken away in the first place, not even for a moment. After the unlocking the device comes anew, the program runs again, and openrazer's driver has it.

No guard is weaker. The keyboard gets the driver that every new keyboard gets at a locked PC, and no other one; the switch stays on, and other kinds of devices wait as before.

## Found on the way: a rule for a wheel that ran without end

`72-logitech-g923-rebind.rules` of the base does the same for Logitech's wheel G923, with one step more: when the other driver refuses, it gives the plain one back. It also listens to the news that a driver was given. So at a locked PC it heard of its own last step as something new and began again: 11 to 18 times in a few seconds in the small VM,
and on until the unlocking. The build puts the same question in front of it. Now it runs twice and ends.

## Seen

VIRTUAL: a small virtual PC with the base's own kernel (7.3.9-ogc1.1), openrazer's module `razerkbd` and the base's two programs, on QEMU's USB keyboard. The keyboard's numbers were given to `razerkbd` with the driver's `new_id`. Each check types a letter and looks whether the kernel says so. `run.py UNPACKED-BASE razer` in
[usb-while-locked/small-vm](../usb-while-locked/small-vm/run.py), with [guest.py](small-vm/guest.py):

| | Before ([output](small-vm/before.txt)) | Now ([output](small-vm/output.txt)) |
|---|---|---|
| Plugged in with the screen open | `razerkbd`, types | `razerkbd`, types |
| Plugged in at the locked PC, with the base's own `razer_mount` | **no driver, does not type** | plain driver, types |
| The same with the changed `razer_mount` and the older program | plain driver, types | |
| The same with both | | plain driver, types |
| After the unlocking | `razerkbd`, types | `razerkbd`, types |
| The rule for the wheel G923 at the locked PC | runs without end | ends after 2 runs |

The 28 checks of [E-552](../usb-while-locked/README.md) passed again in the small VM with the changed program. UNIT: `tests/test_devices_while_locked.py` has a rule that takes a keyboard away, once and again, and a keyboard that was switched off on purpose; `tests/test_start_without_warnings.py` runs the two changed programs of the base.

The whole-PC case `a-usb-device-waits-until-the-pc-is-unlocked` of `lab/edge-cases.py` has such a rule for QEMU's keyboard since this change, with the base's `udev` and `razer_mount`.

## What this does not do

- **No real Razer device was tried [UNTESTED]**, and no wheel.
- A wheel G923 at a PC that is *not* locked was not looked at. Its rule could run in circles there too if the driver refuses one of the wheel's parts.
- A second program that takes the same keyboard away again after TGOS has given the plain driver back wins. The keyboard is then dead until it is plugged in again or the PC is restarted.
