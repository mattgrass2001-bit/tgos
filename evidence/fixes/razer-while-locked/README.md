# A Razer keyboard that is plugged in while the PC is locked keeps typing (E-921; D-471; KI-551)

2026-12-24, for version 0.9. Case PG-02 of the seventh round of the search for edge cases. No released version has the fault.

## What was wrong

From version 0.9 on a keyboard or mouse that is plugged in while the PC is locked gets the kernel's plain driver, and the driver for its model only after the unlocking ([record](../usb-while-locked/README.md)). The kernel has a switch for that, `ignore_special_drivers`.

For 119 keyboards, 113 mice, 7 headsets and 28 other devices by Razer the base has a rule of openrazer's. It starts the program `razer_mount` for each device that comes. The program takes the device away from the plain driver and gives it to openrazer's (`razerkbd`, `razermouse`). While the switch is on, the
kernel refuses the second step. Then the device had no driver at all and typed nothing: a Razer keyboard that somebody plugged in to unlock the PC was dead. So was a Razer device of the PC's own that came back after a sleep or from a KVM switch, when another new keyboard or mouse had come
during the same lock. A keyboard that stayed plugged in was never touched.

## The repair

Two layers, and each is enough by itself for these devices:

1. **`tgos-devices-while-locked` gives a keyboard or mouse without a driver its plain one back** while the switch is on. It does so up to five times for each device at each locking, or such a rule and the program could do and undo it without end, and it says so in the journal. What had no driver before the locking stays without one. This also covers a rule or program that nobody here has read, such
   as an openrazer that a person installs.
2. **The build changes `razer_mount`** (`image/build/quiet-start.py`): while the switch is on it ends at once for a device that does not have openrazer's driver. So the device is not taken away in the first place, not even for a moment. A keyboard that was there before, and has openrazer's driver, goes through the program as ever, which gives the files for its lights to the person. A base whose program has other words there stops the build. After the unlocking the device comes anew, the program runs again, and openrazer's driver has it.

No guard is weaker. The keyboard gets the driver that every new keyboard gets at a locked PC, and no other one; the switch stays on, and other kinds of devices wait as before.

## Found on the way: a rule for a wheel that ran without end

`72-logitech-g923-rebind.rules` of the base does the same for Logitech's wheel G923, with one step more: when the other driver refuses, it gives the plain one back. It also listens to the news that a driver was given. So at a locked PC it heard of its own last step as something new and began again: more than ten times in a few seconds in the small VM,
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
| A known keyboard, while a new one is there too: openrazer's files belong to its group | | yes |
| Something takes the keyboard away four times in all at the locked PC | | plain driver, types |
| Something takes it away again and again | | no driver after the sixth time; `razerkbd` after the unlocking |
| The rule for the wheel G923 at the locked PC | runs without end | ends after 2 runs |

The 28 checks of [E-552](../usb-while-locked/README.md) passed again in the small VM with the changed program ([output](small-vm/e552-again.txt)). UNIT: `tests/test_devices_while_locked.py` has a rule that takes a keyboard away, once and again, and a keyboard that was switched off on purpose; `tests/test_start_without_warnings.py` runs the two changed programs of the base.

The whole-PC case `a-usb-device-waits-until-the-pc-is-unlocked` of `lab/edge-cases.py` has such a rule for QEMU's keyboard since this change, with the base's `udev` and `razer_mount`. On GitHub's machine with KVM the [first version](vm/first-version.txt) of the program, beside the base's own `razer_mount`, passed 45 of 46 checks: the rule took the keyboard away a second time, and it stayed dead. The version now passed all 46, in the whole image built from this branch ([output](vm/whole-image.txt)) and beside the base's own `razer_mount` ([output](vm/program-alone.txt)).

## Review

An independent reviewer repeated the runs, planted 38 faults and found no way to a driver that was closed before. The first version did not hold in these points:

- It gave the driver back once. A second program that takes the keyboard away then left it dead: 10 of 10 keyboards in the small VM, and the one in the whole-PC case. It is five times now.
- A device that no driver can read was tried again at every look until the unlocking, with an error of the kernel each time. These tries count now too.
- The changed `razer_mount` also ended for a known keyboard that came back in the same moment as a new one. It typed, but openrazer could not set its lights until it was plugged in again. A second reviewer found this.
- With the screen open the program looked at the screen at each piece of news about a HID device. It listens to these only at a locked PC now.
- The limit of five held for the first locking only. A keyboard that was there before, and had reached it once, got its driver back 25 of 25 times at the next locking. The count begins anew at each locking now, and a test locks three times.
- A keyboard that somebody had silenced with a rule of their own, or a part of a tablet that its driver leaves alone, got the plain driver when it came back at the locked PC and then a new keyboard came. It kept it after the unlocking. It stays without one now where it was back before the new one came. This was found after the merge, by the search for edge cases that attacks repairs (E-937).
- 11 of the first 38 planted faults were not noticed. The important ones have tests now: a keyboard with several parts, the kernel's switch being off, and the name of that switch in the two places. In a second round 25 of 32 were noticed, and tests for four of the other seven came after it. Not covered by a unit test: the lab rule itself, which only a run on a whole PC shows, and three words that change no driver.

## What this does not do

- **No real Razer device was tried [UNTESTED]**, and no wheel.
- A wheel G923 at a PC that is *not* locked was not looked at. Its rule could run in circles there too if the driver refuses one of the wheel's parts.
- A keyboard that somebody has silenced with a rule of their own, and that comes back at the locked PC in the same moment as a new one (both in one dock), gets the plain driver and types until it is plugged in again.
- A program that takes the same keyboard away more than five times at one locking wins. The keyboard is then dead until it is plugged in again or the PC is unlocked, which asks for its own driver anew.
- A keyboard that somebody has silenced with a rule of their own, and that comes back at the locked PC *after* a new keyboard has come, types until the unlocking. Then the rule takes it away again.
- Somebody who takes a keyboard's driver away on purpose *after* the locking gets it back too, while a new keyboard or mouse has come. The program cannot tell the two apart ([D-471](../../../docs/decisions.md#d-471)).
