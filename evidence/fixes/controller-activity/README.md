# Game controller input counts as desktop activity (D-057, E-127)

The change: `image/files/usr/libexec/tgos/tgos-controller-activity` and the user unit
`image/files/usr/lib/systemd/user/tgos-controller-activity.service`, linked into `graphical-session.target.wants` by
`image/build/build.sh`. Why and how: [D-057](../../../docs/decisions.md#d-057) and item 16 of
[linux-annoyances.md](../../../docs/linux-annoyances.md#16-the-screen-locks-during-a-game-played-with-a-controller).

| File | What it is |
|---|---|
| [on-the-pc.txt](on-the-pc.txt) | The run on the development PC with a made-up controller, the D-Bus calls, KWin's idle notifications (PHYSICAL) |
| [virtual-pad.py](virtual-pad.py) | The made-up controller (`/dev/uinput`) and its script of presses and movements |
| [idle-watch.py](idle-watch.py) | A passive Wayland client that prints KWin's idle notifications (`ext_idle_notifier_v1`) |
| [planted-faults.py](planted-faults.py) | 98 faults planted one at a time in the helper (50 until E-960, 62 until E-966); `tests/test_controller_activity.py` catches all |

## The independent review (2026-12-15)

Three reviewers who had not written the change (code, security, records), each followed by a skeptic who re-ran its evidence.
What they confirmed, and what changed:

| Finding | Change |
|---|---|
| Wii Remote sensor nodes (accelerometer, IR) get `ID_INPUT_JOYSTICK` without buttons, and opening them turns the sensors on (hid-wiimote); hid-steam takes the 2015 Steam Controller out of its mouse and keyboard mode on open | Capabilities from sysfs before the open (a controller button or main axis; no letter keys, no pointer motion); devices bound to the HID drivers `hid-steam` or `wiimote` are not opened and are named once in the journal |
| Hat codes counted as a d-pad for every driver; some drivers put trackpads, analog triggers, sticks or IR points there | A hat code is a d-pad only with the range -1..1; others are measured like any axis |
| A quarter of the range was half of a centered stick's way: analog-only play did not count | A twentieth of the range, at least twice the fuzz and the flat zone |
| At most one call every 20 s, with activity in between dropped: the idle time could reach almost 40 s during play | At most every 5 s, and one more call at the end of the 5 s if there was activity |
| The main loop and closing of files were not tested; a busy loop would have passed | Tests of the loop with a fake select and clock, of every close, of EAGAIN, of a flooding device (at most 16 x 64 events per step) |
| `busctl` was found through `PATH` (the user's own folders first); its error text could add lines to the journal | `/usr/bin/busctl`; error text and device names as one printable line |
| A node could be replaced between the look and the open; the open file was not checked | Device number and inode compared on the open file; capabilities asked again with `EVIOCGBIT` |
| A "not a controller" result was kept until the node changed, so stale udev data could hide a controller | Every device that is not watched is looked at again at each scan |
| Cheap sandboxing was missing | `RestrictNamespaces`, `MemoryDenyWriteExecute`, `SystemCallFilter=@system-service`, `RestrictSUIDSGID`, `UMask=0077`, `CPUQuota=20%`, `TasksMax=8` (no new privileges and seccomp in [on-the-pc.txt](on-the-pc.txt); the CPU, task and memory limits and the umask seen in effect by the second check below) |
| The records said Proton games outside Steam "often" lack an inhibitor; Heroic and Lutris hold one, and Steam does for any controller activity it sees | Records say who holds the screen awake and who is left; impact lowered to "low to medium" |
| The records said Plasma 6.6 had not fixed it "and in 6.7.1 and later" it is part of a switch; the plugin was on in 6.7.0 only | Corrected; the base pinned for 0.1.8 (Plasma 6.8.4) named |
| The records called this item (then numbered 15) PHYSICAL and said KWin's idle reset could not be seen | The item is UNIT with the service tried on the PC; `idle-watch.py` shows KWin's idle notifications resuming at each call (PHYSICAL) |
| A detail of private settings was in the records | Removed |
| Two base rules found in the sweep were recorded only in passing | KI-83 and KI-84, [record](../../physical/base-input-access-2026-12-15.md) |
| VRR note: "worst on OLED" was in neither source; the change was also in 6.3.6 | Corrected |

A second check of the fixed version (one verifier, the same day) found the name of hid-steam's driver wrong in the code and the tests (`steam`;
the kernel's `struct hid_driver` calls it `hid-steam`, read in this PC's module), so the 2015 Steam Controller would still have been opened;
five gaps in the tests (joystick buttons without axes, the wheel, pedal and rudder axes, a late loop giving `select` a negative timeout, garbage
in sysfs, pointer motion on the open file); a wider list of controllers left out (the Steam Deck's controls, the Wii U Pro Controller, the
Balance Board); and two more details of the private setup in the records. All were fixed or removed. It ran the fixed helper on the PC with all
of the unit's limits in effect (`cpu.max 20000 100000`, `pids.max 8`, `memory.max 96M`, umask 0077, no new privileges, seccomp) and got the
expected four calls. The tests then caught 50 of 50 planted faults.

Left as they are, with reasons: a new controller is seen up to about 6 s after it appears (a 3 s scan, no udev monitor); other
drivers' open functions were not all read (the two known to change a device are left alone); a stick held perfectly still is no
activity (no events, as in KWin's plugin).

Not shown: a lock or sleep timeout that did not fire, a real controller, Bluetooth, and the unit started by an image.

Later (E-725, 2026-12-23, UNIT with a stand-in for the controller): Linux says 0 for an axis until the controller's first report. A stick that rests at 128 of 0 to 255 so looked moved each time a controller was plugged in or came back, and one that came
back every four minutes kept the screen unlocked for the two made-up hours of the trial. The first report of such an axis now only says where it rests ([KI-413](../../../docs/known-issues.md), `tests/test_controller_activity.py`).

## How often it wakes (2026-12-29)

E-966, [KI-579](../../../docs/known-issues.md), [D-484](../../../docs/decisions.md#d-484). UNIT.

The program waited for the next report of each controller. Some controllers send one every millisecond while a stick moves, and some while it only trembles.

| A minute with 1000 reports a second | Waits before | Reads before | Waits now | Reads now | Calls to the desktop |
|---|---|---|---|---|---|
| a stick goes in circles | 60,000 | 60,000 | 42 | 17 | 12, before and now |
| the sticks tremble by less than counts | 60,000 | 60,000 | 486 | 485 | none, before and now |
| the controller says nothing | 20 | 0 | 20 | 0 | none, before and now |

The numbers come from the class `Kernel` in `tests/test_controller_activity.py`, a stand-in for `drivers/input/evdev.c` as read in Linux's source: what a file has refused is left out, a report with nothing left in it wakes nobody, and
of events that are not fetched in time only the newest stay. The clock is made up too. With real time, a pipe in place of the kernel and a report every millisecond, the version before woke about 975 times a second and used 4.8 % of one processor core of a container that was busy with other tests (3.0 and 3.1 % when it was idle). The new one woke once a second and used 0.11 % while a stick moved, and 8.1 times and 0.12 % while the sticks trembled. The script is [how-often-it-wakes.py](how-often-it-wakes.py), its output [how-often-it-wakes.txt](how-often-it-wakes.txt).

Six evenings with random presses, pushes and pauses are in the tests, and 200 more ran once: every press was told within 5 s, and nothing without a reason.

A second review found that the first form of this change missed a stick that is pushed and let go within a quarter of a second, also on a controller that lies still otherwise: it always paused for a quarter of a second after a look that counted nothing. The pause now begins with 16 thousandths of a second and doubles while the reports go on. In ten minutes with such a push every 1.37 s (120 to 300 thousandths of a second long), 110 calls came with each length, and 121 with the version before. The same review planted 29 faults of which the tests missed 17; their tests are in.

A third review found two presses that were lost. The first form of this change slept through the 5 seconds after a call. The kernel hands out nothing of a controller that has gone, so a press just before one was unplugged was lost, and the controller could look unused. The program now waits for the first press of a button in these 5 seconds, reads it at once and tells it at their end. And a controller that came back within the 5 seconds was not asked to leave its sticks out, so trembling sticks could push a press out of the kernel's memory. The table and the output are from the version with both repairs. A button that a controller repeats by itself wakes the program four times a second in the 5 seconds.

What is given up: a stick that is pushed and let go within a quarter of a second may not count if the controller's sticks tremble all the time.

Not shown: the real kernel's part and the cost on a PC. The lab's case `a-controller-with-a-thousand-reports-a-second` (`lab/edge-cases.py`) measures both with a controller made by `uinput`, and fails above 1 % of a core or 20 wakes a second. It has not run yet.
