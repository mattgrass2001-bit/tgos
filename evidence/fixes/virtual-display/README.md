# Sunshine's virtual display is not on the network (E-602; D-301; KI-347)

2026-12-23, for the version after 0.1.10.

## Why

`ujust setup-sunshine` can add an entry "Virtual Monitor" to Sunshine. A stream that is started with it gets a display of its own, with the size of the other device's screen. The base makes that display with KDE's `krfb-virtualmonitor` (`/usr/libexec/sunshine-start-vmon`).

That program could be reached from the network. Nothing in the base uses that: Sunshine takes the picture from the desktop. The makers of the base get the details first. They are added here afterwards.

## What was done

`image/build/virtual-monitor.py` changes the script. `unshare --map-current-user --net` gives the program a network of its own that has no way out. It still reaches the desktop, D-Bus and PipeWire, because those are files. Where the PC does not allow such a network, the program starts all the same and the script says so. A new password at each start then keeps other computers out. The
file with the program's number moves from `/tmp` to the person's own folder in `/run`.

## What was seen

| What | Where | Output |
|---|---|---|
| The changed scripts with stand-ins for the program and for `unshare`: another network, another password each time, a start without the right to a network of its own, and the end of the stream. 20 tests; all 26 planted faults are noticed | UNIT | `tests/test_virtual_monitor.py` |
| The case `a-virtual-display-is-not-on-the-network` with the whole image, in Plasma: the display is made, the other one goes off, the program listens in a network of its own, and nothing answers at the PC's address. When the stream ends, all is as before. The published 0.1.9 fails two of the eight checks, as expected | VIRTUAL, on GitHub's machines with KVM: 8 of 8 | [this build](vm/this-build.txt), [0.1.9](vm/0.1.9.txt) |

## What was not shown

- What somebody in the same network could do before the change was read, not tried.
- No real PC, and no stream with Sunshine, which is not in the image.

A reader who had not written the change found no fault in it. They corrected two sentences that said too much, about the keyboard and about the password, and asked for the check that the program really listens in its own network.
