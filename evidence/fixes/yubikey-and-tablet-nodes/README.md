# Challenge-response with a YubiKey, and tablets with OpenTabletDriver (E-925, D-474, KI-556, KI-557)

2026-12-24, for the version after 0.1.10. Levels: **VIRTUAL** for the small VM, **UNIT** for the tests. No real YubiKey, no real tablet and no whole TGOS was used.

## What was wrong

`72-tgos-input-access.rules` (D-075) takes the device nodes of keyboards and mice away from the programs of the person at the screen. Two kinds of devices were caught by it that people use on purpose:

| Device | Why the rule took its node | What did not work |
|---|---|---|
| A YubiKey whose interface for one-time codes is on. That interface is a keyboard: it types the codes | The base gives the USB node and the hidraw nodes (`69-yubikey.rules`: "needed for challenge/response to work correctly"). The USB node has a boot keyboard interface, and the descriptor of the hidraw node declares keys | `ykchalresp`: "USB error: Access denied (insufficient permissions)". `ykman otp calculate`: "Failed to connect to YubiKey". KeePassXC was not run; a forum report quotes the first message from it |
| A drawing tablet with a boot mouse or keyboard interface (many of Huion's and others') after `ujust opentabletdriver install` | Bazzite's recipe installs OpenTabletDriver's rules as `71-opentabletdriver.rules`. `udev` reads that file before TGOS's | OpenTabletDriver reads a name from the tablet through the USB node. It gets "Permission denied" and does not know the tablet |

## What was done

- **YubiKeys:** the rule leaves the USB node of a device with Yubico's vendor number alone, and the hidraw nodes whose own HID device has that number. A node still has to have the right from a rule of the base. The event node goes, as every keyboard's does.
- **YubiKeys without a smart-card interface** (for example "OTP+FIDO"): one more line. The kernel's last event for a new device is `bind`. The base's `69-yubikey.rules` passes it over, and the USB node then has no tag `uaccess` anymore, but the person still has the right. When another account comes to the
  screen, logind asks for the tag, passes such a node over, and the first account keeps it. Now TGOS's file writes down in the key's own record that it still had the tag (`TGOS_YUBIKEY`), and a line for `bind` puts the tag back where that stands. So a device of Yubico's that the base does not know stays closed, and so does a key that a file of the administrator's closes.
- **Tablets:** `build.sh` changes two lines of the recipe ([diff](recipe.txt)). The rules are installed as `72-zz-opentabletdriver.rules`, between TGOS's file and `73-seat-late.rules`; the old file goes, and `uninstall` removes both. The build stops when `just` cannot read the recipe, or when its lines that contain
  `rules.d` are not the two expected ones. A change anywhere else in the recipe passes. The rest names a commit on GitHub, for example, and changes for reasons of its own: a comparison of the whole recipe would stop the build at new bases that change nothing here.

An independent review ran the first version and found that an account that had left the screen kept the USB node of a YubiKey without a smart-card interface, that some limits had no test, and that the texts promised more of the build's check than it does. A second one found that the line for `bind`, which first asked for the base's property `ID_SECURITY_TOKEN`, opened a key again that a file `71-...` in `/etc/udev/rules.d` had closed. This is the repaired version.

## In a small VM

[`run.py`](run.py) starts the base's own kernel (7.3.9) with the base's `udevd` (262.2) and all its rules. [`guest.py`](guest.py) is the first program in it. It plays USB devices over USB/IP: a YubiKey 5 with a secret for challenge-response in slot 2, the same without a smart-card interface, a device with Yubico's
vendor number and a product number that the base does not know, a keyboard that `openrgb-udev-rules` names, and a tablet. The programs are the base's own `ykchalresp` and `ykman`. The person at the screen is account 1000, then 1001. logind itself does not run: a hand-written file says who is at the screen, and
`guest.py` does logind's step at a change as its source has it (`logind-seat.c` of systemd 262.2: an event `change` for every device that has the tag then). "before" is the rule of `dev` at `ae80e48f` with the tablet's rules as file 71; "after" is the new rule with file 72-zz. [Output](vm.txt):

| Question, as the person at the screen | before | after |
|---|---|---|
| The USB node of both keys, and the hidraw node of their keyboard interface | refused | open |
| Their event node | refused | refused |
| `ykchalresp -2 test` | Access denied (asked with the first key only) | the right answer with both |
| `ykman otp calculate 2 74657374` | Failed to connect (the first key only) | the right answer with both |
| The unknown device with Yubico's vendor number: USB node, hidraw node of the keyboard interface, event node (its FIDO interface is open, as every maker's) | refused | refused |
| A keyboard that also calls itself a security key and a smart-card reader: USB, hidraw and event node | refused | refused |
| The tablet's name, asked for as OpenTabletDriver does | Permission denied | `HUION_T173_000000` |
| The tablet's event and mouse node | refused | refused |

**When another account comes to the screen,** with the key plugged in all the time. The key without a smart-card interface:

| Rules | Its USB node for 1001, now at the screen | Its USB node for 1000, who was there before |
|---|---|---|
| after | open | refused; open again when 1000 is back |
| after, without the line for `bind` | refused | open: a program that 1000 left running takes the code that the key types for 1001 |
| Bazzite, without TGOS's file | refused | open, the same |
| after, with a file `71-close-yubikey.rules` that takes the tag away | refused | refused |

The key with a smart-card interface and the tablet go from one account to the other with the new rule. The unknown device and the keyboard stay closed to both accounts.

**What the open nodes cost.** We tried it in the same VM. A program of the person that reads the key's hidraw node gets every key that the YubiKey types, while the desktop gets them too. A program with the USB node can take the interface from the kernel's driver and gets the typed code alone; the desktop gets nothing.
Bazzite gives the same nodes, and the event node too. What a real keyboard types is not in these nodes. A right on a node counts when a program opens it: a program of 1000 that has had the USB node open since before still takes the code while 1001 is at the screen. No `udev` rule ends that; unplugging the key does. [D-474](../../../docs/decisions.md#d-474) weighs it.

**Until 0.9.** The rule of 0.1.9 and 0.1.10 with the file `72-zz-yubikey.rules` that KI-556 names: `ykchalresp` and `ykman` give the right answer with both keys, and the nodes go from one account to the other ("before, with the file that KI-556 names").

## Tests

- `tests/test_input_access.py`, part 7: 23 new cases. On the old code [13 fail](tests-on-old.txt): one older test that names the rule's line, and 12 of the new cases. The other eleven say "control" and pass there; they guard against an exception that is too wide.
- [Planted faults](planted-faults.txt), one at a time in a copy; the tests notice each of the twelve. The first idea for the repair, to ask only for the property `ID_SECURITY_TOKEN`, is one of them. `fido_id` gives that property to every hidraw node whose own description names FIDO, so the keys of another maker's keyboard with
  such a description would be readable. The line for `bind` without the question for the key's record is another: it would give the USB node of a device that the base does not know.
- `udev-check.py` passes on the base's rules with the new file.

## The list of OpenTabletDriver

Its rules name tablets by their USB numbers. The file made with the project's own `generate-rules.sh` (0.6.7) from all of its 339 tablet files has 249 numbers, none of them in `60-openrgb.rules`
(1047 numbers) and none of Yubico's. One belongs to no tablet but to a Bluetooth adapter for tablets (FlooGoo FMA100). The recipe always loads the newest release, so a later list can hold more.

## Not shown

- A real YubiKey, KeePassXC (a Flatpak) and Yubico's own app.
- A real tablet, OpenTabletDriver itself, and the recipe from its download to the end: a test runs the two changed lines, with the rest of the recipe left out, also `uninstall` straight from the old file.
- The recipe on a PC with the finished image. The image's build made the two changes and its check passed, for both editions (2026-12-29, E-927).
- logind itself. Its step at a change of the account was rebuilt from its source.
