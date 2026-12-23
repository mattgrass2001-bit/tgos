# Two services of root that start only where they are used (E-544; D-266; KI-312)

2026-12-23, for the version after 0.1.10. It goes on from [systemd's services for containers](../container-services/README.md) (E-540), whose check of the build sees only sockets that stand in a unit.

## What was found

A VM case listed every local socket of a process of root on a running PC with an open desktop, and tried each as a program without root ([output](vm/first-look.txt), a developer build of the version after 0.1.10, VIRTUAL). Of 56 sockets, 32 answer every program and 24 only root. All 32 were read:

| Socket | What answers | Kept open because |
|---|---|---|
| the system bus | dbus-broker | every desktop program uses it; its rules were read before (`dbus-check.py`) |
| the journal (4) | `systemd-journald` | programs write their messages there |
| `notify`, `io.systemd.Manager`, `ManagedOOM` (3) | systemd itself | messages count only from processes that it knows; changes need root or go through polkit; the memory list answers only `systemd-oomd` |
| logins, names of accounts, addresses, the PC's name (6) | `systemd-logind`, `-userdbd`, `-resolved`, `-hostnamed`, systemd itself | the desktop asks them all the time |
| `io.systemd.Credentials`, `AskPassword`, `FactoryReset`, `systemd-oomd` (4) | systemd's helpers, started at the first question | they answer for the account that asks; for more, polkit asks for an administrator's password; `systemd-oomd` takes only what the session's own systemd says |
| `report` (5) | `systemd-report`'s sources | facts and numbers only; the one that signs a report does it for root only |
| printers, names in the home network, smart cards, Kerberos tickets (4) | CUPS, Avahi, `pcscd`, `sssd-kcm` | used by the desktop, or started only at the first question; smart cards and tickets go to the account that they belong to or through polkit |
| **home areas (2)** | **`systemd-homed`, running from the start** | **closed: only a PC with a home area needs it** |
| **company networks (2)** | **`gssproxy`, running from the start** | **closed: only a PC with a Kerberos key needs it** |

One more in the output is an address of `systemd-udevd` that the kernel named: its helpers say there that they are done, and it listens only to those that it started. What each socket is for stands in `image/build/open-sockets.txt` and, for the six that belong to no unit, in `lab/edge-cases.py` (`MADE_BY_ROOT`).

## What was done

- `50-tgos-when-used.conf` for `systemd-homed.service`, for its two helpers (`systemd-homed-.service.d`) and for `gssproxy.service`. Each has conditions of which one must hold. For home areas: `systemd-homed`'s own folder, `/var/lib/systemd/home` or `/etc/systemd/home`, holds an account or a key, or the file `/etc/tgos/home-areas` is there. For `gssproxy`: `/etc/krb5.keytab` is there, or something is in `/var/lib/gssproxy/clients`. So a PC that has made a home area, or has joined a network with Kerberos
  in the usual way, keeps the service.
- The VM case `sockets-of-root-that-any-program-reaches` fails when a socket that programs reach is not among those that were read, when one of the two runs on a PC that does not use it, when the bus or a new session waits over 3 s because of the sleeping service, and when one of the two does not start by itself on a PC that uses it.

## Seen

| What | Level | How |
|---|---|---|
| systemd knows each condition, one that holds is enough, and none looks into `/home` | UNIT | `tests/test_when_used.py` |
| systemd, `systemd-homed`, `gssproxy` and the bus of the base in namespaces, with the drop-ins: a question for home areas is refused in 6 to 7 ms (3 ms with the service running); a home area in a folder is made, stopped, started over the bus and removed | UNIT, by the review | by hand, without a VM |
| A whole PC with the image of this branch | VIRTUAL: 9 of 9 checks with a developer build ([output](vm/this-build.txt)); the published 0.1.9 fails 3 of them ([output](vm/published-0.1.9.txt)) | the VM case |

Not shown: a real Kerberos network, a home area with encryption or on a USB drive, and a real PC.

## What stays open

- `gssproxy` with settings of one's own in `/etc/gssproxy` and a key in another place stays off. A home area that comes from another PC, on a PC that knows neither it nor that PC's key, is not found. For both [the page for players](../../../docs/when-something-goes-wrong.md) says what switches the service on.

## Review

An independent review ran the base's own programs in namespaces, with and without the drop-ins, and planted 11 faults. What it found, and what changed:

- **The conditions looked into `/home`.** systemd itself looks at them, for every start that something asks for. With a stand-in for a network drive that does not answer, one question on the bus left systemd waiting, and `systemctl` with it. The conditions name `systemd-homed`'s own folders now, which are on the PC's disk; the review tried that form too, and nothing waited.
- The way back in the drop-in left out that `/etc/tgos` has to be made first.
- `gssproxy` with a key in another place stays off; the text said that every PC that uses it keeps it.
- The VM case asked `homectl` before it looked whether the service had started by itself, and that question starts it. It looks first now. Its limits of 10 s were too wide; they are 3 s.
- 8 of its 11 faults went unnoticed. The stand-in of the VM case knows restarts, the missing folder and failing sessions now, and all of them are noticed.
