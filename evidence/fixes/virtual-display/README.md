# Sunshine's virtual display is not on the network (E-602; D-301; KI-347)

2026-12-23, for the version after 0.1.10.

## Why

`ujust setup-sunshine` can add an entry "Virtual Monitor" to Sunshine. A stream that is started with it gets a display of its own, with the size of the other device's screen. The base makes that display with KDE's `krfb-virtualmonitor` (`/usr/libexec/sunshine-start-vmon`).

That program is made for remote screens. It offers the new display to other computers over VNC. In its source (`krfb/main-virtualmonitor.cpp`, `krfb/rfbserver.cpp`, read on 2026-12-23) it listens at every address of the PC, and whoever knows the password may also use the keyboard and the mouse, unless the person has switched that off for `krfb`. The base's
script gave it one password for every PC. The base's firewall zone lets every port above 1024 in.

Sunshine takes the picture from the desktop. Nothing in the base uses the VNC part.

## What was done

`image/build/virtual-monitor.py` changes the script. `unshare --map-current-user --net` gives the program a network of its own that has no way out. It still reaches the desktop, D-Bus and PipeWire, because those are files. Where the PC does not allow such a network, the program starts all the same, with a new password at each start that nobody is told. The
file with the program's number moves from `/tmp` to the person's own folder in `/run`.

## What was seen

| What | Where | Output |
|---|---|---|
| The changed scripts with stand-ins for the program and for `unshare`: another network, another password each time, a start without the right to a network of its own, and the end of the stream. 20 tests; all 26 planted faults are noticed | UNIT | `tests/test_virtual_monitor.py` |
| @@SEEN602@@ | | |

## What was not shown

- No real PC, and no stream with Sunshine, which is not in the image.
- "Fix Error 503" in the same menu switches off KWin's question whether a program may see the screen, for every program. It is the person's own choice there and stays as it is.
