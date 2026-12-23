# Sunshine's virtual display is not on the network (E-602; D-301; KI-347)

2026-12-23, for the version after 0.1.10.

## Why

`ujust setup-sunshine` can add an entry "Virtual Monitor" to Sunshine. A stream that is started with it gets a display of its own, with the size of the other device's screen. The base makes that display with KDE's `krfb-virtualmonitor` (`/usr/libexec/sunshine-start-vmon`).

That program is made for remote screens. It shows the new display to other computers over VNC. By its source (`krfb/main-virtualmonitor.cpp`, `krfb/rfbserver.cpp`, read on 2026-12-23) it listens at every address of the PC, and whoever knows the password sees the picture. Keyboard and mouse are not passed on for such a display, by the same source: that needs a
permission of the desktop that this program does not ask for. The base's script turns the other displays off meanwhile, so the picture shows the whole desktop. The script gave it one password for every PC. The base's firewall zone lets every port above 1024 in.

Sunshine takes the picture from the desktop. Nothing in the base uses the VNC part.

## What was done

`image/build/virtual-monitor.py` changes the script. `unshare --map-current-user --net` gives the program a network of its own that has no way out. It still reaches the desktop, D-Bus and PipeWire, because those are files. Where the PC does not allow such a network, the program starts all the same and the script says so. A new password at each start then keeps other computers out, but not other accounts of the same PC, which can read it. The
file with the program's number moves from `/tmp` to the person's own folder in `/run`.

## What was seen

| What | Where | Output |
|---|---|---|
| The changed scripts with stand-ins for the program and for `unshare`: another network, another password each time, a start without the right to a network of its own, and the end of the stream. 20 tests; all 26 planted faults are noticed | UNIT | `tests/test_virtual_monitor.py` |
| The case `a-virtual-display-is-not-on-the-network` with the whole image, in Plasma: the display is made, the other one goes off, the program listens in a network of its own, and nothing answers at the PC's address. When the stream ends, all is as before. The published 0.1.9 fails two of the eight checks, as expected | VIRTUAL, on GitHub's machines with KVM: 8 of 8 | [this build](vm/this-build.txt), [0.1.9](vm/0.1.9.txt) |

## What was not shown

- That a stranger could watch the display before the change was read in the script and the source. In a VM with 0.1.9 the program answered at the address of the PC. Nobody looked at the picture that way.
- No real PC, and no stream with Sunshine, which is not in the image.
- "Fix Error 503" in the same menu switches off KWin's question whether a program may see the screen, for every program. It is the person's own choice there and stays as it is.

A reader who had not written the change found no fault in it. They corrected two sentences that said too much, about the keyboard and about the password, and asked for the check that the program really listens in its own network.
