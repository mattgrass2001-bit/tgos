# Controllers that udev takes for something else

2026-12-24, E-960. Issues [KI-570, KI-571 and KI-572](../../../docs/known-issues.md), decisions [D-480](../../../docs/decisions.md#d-480) and [D-481](../../../docs/decisions.md#d-481).

**The question.** An Xbox Elite Series 2 over Bluetooth does nothing in Steam or in games on TGOS, with most of its firmware versions. Pedals and handbrakes without buttons do nothing on any
Linux with systemd's rules. Is the cause what the code says, does the change repair it, and does a keyboard still stay closed to the player's programs?

| File | What it is |
|---|---|
| [on-the-base.py](on-the-base.py) | the base's own `systemd-hwdb` and `udevadm test` (systemd 262.2, base 45.20261221) on a made-up `/sys` with 18 devices: with the base's files alone, with TGOS's files before the change, and with them after it. About 7 s, in a throwaway container |
| [on-the-base.txt](on-the-base.txt) | its output |
| [descriptors/](descriptors) | the report descriptors of an Elite 2 (firmware 5.23, the same after the base's HID-BPF program, and the older firmware) and of an Xbox One S pad, from the issues and documents of the driver [xpadneo](https://github.com/atar-axis/xpadneo), commit `b4af7636` |

**What it shows (UNIT; the base's udev, devices that do not exist).**

- **Elite 2 over Bluetooth.** It declares a keyboard in the same HID device as its sticks and buttons, for the keys that its owner puts on a button in the Xbox Accessories app. udev's `input_id` sees the
  keys and says "keyboard". The base still gives its nodes to the player's programs, by a rule for its name; `72-tgos-input-access.rules` took them away. systemd's hardware database calls it a controller for firmware 5.17
  only: with that one the event node stayed, and the hidraw node, which Steam reads, was taken. After the change it is given as in the base. The rows for 5.13 and 5.17 use the descriptor of 5.23 under
  their own version number: SDL's test data has the same bytes for 5.17, and for 5.13 none was found.
- **The older firmware** (`045E:0B05`) calls itself "Xbox Elite Wireless Controller", a name that no rule of the base knows, so the base gives its event node to nobody. TGOS now gives it.
- **Keyboards** are taken as before, also one under the controller's name, and one that gives itself the controller's numbers: the exception asks for the controller's own parts as well.
- **Pedals and handbrakes** without a button, or with a single one, get nothing in the base unless systemd's database names the model. After the change they count as game controllers. A controller's motion sensors
  do not.

**Read, not run:** `hid-tmff-new.ko`, `hid-t150.ko` and `hid-hori.ko` of the base, disassembled: the first two send the wheel a command when its event node is opened, the third looks at the name of the program that opens it. Their
driver names (`tmff2`, `hid-t150`, `hid-hori-control-systems`) were read from the modules. The help page of [hid-tmff2](https://github.com/Kimplul/hid-tmff2) says that an opened wheel draws more power and runs its fan.

**On a virtual PC (E-965, VIRTUAL).** The lab's case `controllers-that-also-type` makes six devices with `uinput` and asks, as the person at the screen, which of them can be opened. [The first run](vm/first-run.txt): the
Elite 2, the pedals and the handbrake can; a keyboard, a keyboard with a knob and an "Elite 2" without buttons can't. Its check of `gamemoderun` with a setting failed, because the image under this one kept TGOS's older script;
`build.sh` now replaces it, and [the second run](vm/second-run.txt), with a build made that way, passed all its checks: `gamemoderun` hands a setting with a space in it to the program (KI-573).

**Not shown:** no real controller, pedal or wheel was used, no Steam and no game. **[UNTESTED]**

The tests: `tests/test_input_access.py` (`test_ki570_`, `test_ki571_`) and `tests/test_controller_activity.py`.
