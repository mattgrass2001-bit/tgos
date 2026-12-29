# TGOS says when one of its own guards is off (E-924; D-473; KI-555)

2026-12-24, for version 0.9. Level: UNIT; no PC and no VM was started.

## What was found

Two protections are services that no check reads: `tgos-kernel-guards` closes parts of the kernel to programs without root, and `tgos-devices-while-locked` holds new devices back at the locked PC. When one is masked, fails or hangs, only the journal said so. K-14 shows a masked unit as "services switched on or off", without the protection, and nothing of a failure.

## Seen

The base's own systemd 262.2 ran the image's two unit files in namespaces of its own ([`boot.sh`](../real-systemd/boot.sh) with [`states.sh`](states.sh)), and `tgos.status.guards` asked it in each state ([output](states.txt)):

| State of the two services | What `tgos status` says |
|---|---|
| never started | both are named. For the second it adds that it starts with the desktop |
| both work | nothing |
| masked while they run | nothing: they are on until the restart |
| masked | both are named, with `sudo systemctl unmask` |
| both fail at every try | both are named: one is `failed`, the other waits for its next try (`auto-restart`) |
| both hang, at their first try | nothing until systemd gives them up |
| both hang, after their time | both are named: one is `failed`, the other tries again (`NRestarts` is 1) |
| a system without the two units | nothing |

[`start.sh`](start.sh) then let the same systemd start the real units in the image's own order, together with the check at the start of the PC (`tgos-status.service`; it and the second service with their real programs), on a machine that
had been up for more than a minute, like a PC whose passphrase was typed late ([output](start.txt)):

| Start | What the check at the start says | What `tgos status` says later |
|---|---|---|
| the login screen waits 0, 0.5 and 3 s (its `udevadm settle`) | nothing; with 3 s the second service still waited in systemd's queue | nothing |
| without the desktop | nothing | the second service is named, and that it starts with the desktop |
| `systemd.mask=tgos-kernel-guards.service` on the kernel's command line | named, with the command that removes this start option | the same after `systemctl unmask`, which does nothing there |
| both programs hang, and another service keeps the start from ending | nothing | the guards of the kernel are named 45 s after the start, both 60, 90 and 120 s after it |

The first version of this code gave every service one minute from the start of the kernel. An independent review found that it named the second service on a PC without a fault, and
[the same runs](start-first-version.txt) show it for a wait of 0.5 and 3 s. The time is gone now: `tgos.status.guards` asks systemd whether the service still waits, runs for the first time or has failed before.

What was not real: the program of the kernel's guards (a stand-in that ends well, fails or hangs), in `states.sh` also the second one; there the 30 s and 45 s that they get were 4 s; the login screen (`sleep`); the condition of the second
unit (this machine's kernel knows no USB); and the rest of the start.

`tests/test_status_guards.py` gives these answers with a stand-in `systemctl`, and also none, an error and one that hangs (it is given up after 10 s). The verdict, the exit code and the last lines of `tgos status` are the same with
and without the note, and both views of the dashboard show it. On the old code `tgos status` did not ask systemd for the two services, and named neither.

## Not shown

- A real PC, and a whole PC with a failed service or with a passphrase that was typed late. With `tgos-kernel-guards` masked, a whole virtual PC said it and gave the command, and after that command and a restart it said nothing (E-927, 2026-12-29, the case `a-players-own-start-options`, [output](../missing-words/vm/whole-image.txt)).
- That a guard works when nothing is said. The line only says that one may be off ([D-264](../../../docs/decisions.md#d-264) says how the guards themselves were tried).
- What the check at the start of the PC cannot say yet: a service that hangs or fails later, and one that systemd left out of the start, are named at the next check. While another service hangs and keeps the start
  from ending, one that waits for its turn or was left out is not named at all.
- `rpm-ostree kargs --delete-if-present=systemd.mask=...` on a PC. That the base's `rpm-ostree` has this option was read from its help. An option written without `.service` has to be named as `rpm-ostree kargs` lists it.
