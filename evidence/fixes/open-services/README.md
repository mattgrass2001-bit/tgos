# Services of root that ask nobody (E-489; D-240; KI-267)

2026-12-22, for the version after 0.1.10.

E-488 read what polkit answers without a password. A service of root can also answer without asking polkit at all. Then only the bus's policy files say who may call it. Here every name on the system bus of Bazzite 45.20261221 was read: which
ones an ordinary program may ask for more than reading, and who decides there. The policy files open 73 names and one interface in this way. Three of the names are closed now; [the list](../../../image/build/bus-answers.txt) names the rest,
by who decides. (For five of them the image has only the policy file and no service.)

The NVIDIA edition has one name more, and the build of 2026-12-23 stopped at it: `nvidia.powerd.server`, the bus name of `nvidia-powerd`, which runs as root and shares a laptop's power between processor and graphics card (Dynamic Boost). Every program may call it. NVIDIA's own OpenGL and Vulkan driver does so from inside
each game: by its strings it sends how long pictures take and listens for a limit of the frame rate. So the name cannot be root's alone, and it stands on the list. The program's code is not public; its strings and its manual were read, and what it does with a wrong message is not known. The other checks of the build that
read the bus, polkit, sockets, modules and kernel settings were run on that edition's files afterwards and found nothing more.

## What was found

| Service | Who may call it | What it does for them |
|---|---|---|
| Waydroid's (`waydroid-container.service`, Waydroid 1.6.3), for Android apps | every program of every account, a service without a login too. The bus starts it when somebody calls | It runs as root, loads Android's images from the internet without a password (it asks for one only before it takes them from another source), and builds the container from what the caller tells it. It takes a session only from a program of the account that the session names, and lets everybody stop or pause it. **It does this on every PC, also where nobody has ever wanted Android apps** |
| `ratbagd` 0.18, for the settings of mice (the program Piper) | the same | It writes into the mouse what its buttons do, rows of keys too, and the mouse keeps it. TGOS closed the same door for `input-remapper` in [D-076](../../../docs/decisions.md#d-076) |
| `cardwired` 0.12.4, which hides graphics cards from programs | the same. It runs on every PC | It runs as root with a program of its own in the kernel (eBPF). A caller changes for everybody which graphics cards programs can open, which programs may, and its settings |

All three are in the base of 0.1.8, too (`waydroid`, `libratbag-ratbagd` and `cardwire` stand in [its package list](../../M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)).

## What was done

- **Waydroid's service runs only on a PC whose owner has set Waydroid up**: a drop-in with `ConditionPathExists=/var/lib/waydroid/waydroid.cfg`. This file is there once `ujust configure-waydroid` has set Waydroid up, which asks for the
  password. From then on the service works as before, for every program.
- **Waydroid's menu entry says how to set it up.** Without this, a click on it would open Waydroid's own window for the first set-up, which works through the service and could only fail. `image/build/waydroid-menu.py` puts the message in, and
  stops the build when the base's Waydroid has another service, another place for its settings or another menu entry.
- **Only root and the group `wheel` may call `ratbagd`, or change something at `cardwired`**, by files that replace their own, as for `input-remapper`. Everybody may still read `cardwired`'s state, which Bazzite's start of Steam does.
- **The build stops at a new service of this kind.** `image/build/dbus-check.py` reads the bus's whole configuration and stops if a program may ask a name for more than reading, and the name does not stand in the list.

## Seen

| What | Level | How |
|---|---|---|
| With TGOS's files the check passes. It stops at `ratbagd`'s own file and 6 other ways to open or break it, at 3 ways to open `cardwired`, and at 19 kinds of new openings; it passes 11 harmless ones | UNIT | `tests/test_open_services.py` |
| The menu entry's message, and 7 kinds of another Waydroid that stop the build | UNIT | the same |
| The check passes the real bus configuration of the base with TGOS's files, and stops without them; the step for the menu entry changes the base's own file | by hand, 2026-12-22 | `dbus-check.py --root` and `waydroid-menu.py --root` on files of the unpacked base |
| A whole PC | VIRTUAL, 2026-12-22: 10 of 10 checks on a build with the new base ([output](vm/new-base.txt)). With 0.1.8 four of them fail: Waydroid's service starts for a program on a PC without Waydroid, an account outside `wheel` reaches `ratbagd` and changes a setting of `cardwired`, and the menu entry says nothing ([output](vm/0.1.8.txt)) | the VM case `services-of-root-that-ask-nobody` |

Not shown: Waydroid itself after the change, the message on a screen, Piper, a mouse with such settings, a PC with two graphics cards. The Nvidia edition has another package for Waydroid (`waydroid-nvidia`); whether the build passes there
shows the image check of the pull request.

The first try in a VM with `cardwired` closed failed at one check ([output](vm/new-base-first-try.txt)): `cardwire list` also asks for `Status`, which TGOS's file did not let through, so a second account saw no graphics cards. It does now, and the lab checks it.

## What it costs

- Waydroid is set up in a terminal, with `ujust configure-waydroid`, and no longer from its menu entry.
- A second account that should use Piper, or switch graphics cards, has to be in `wheel`.

## What stays open

- On a PC with Waydroid every program can still call its service. After `ujust configure-waydroid reset` the service runs on until the next start of the PC (or `sudo systemctl stop waydroid-container`).
- Programs of the administrator can still call `ratbagd`, `cardwired` and `input-remapper`, and they may type through `/dev/uinput` anyway, which Steam needs.
- The list says who decides, not that each service does it right. It was read from the policy files, the programs' own words and, for Waydroid, its source.
- Nothing was reported to Bazzite, Waydroid, libratbag or Cardwire.

## Review

Another agent (Opus 5.6) reviewed the first version on 2026-12-22 by reading and with unit tests. Both closures held. What it found, and what changed:

- The check of the bus passed rules that name no service, took a rule for "requested replies" for one about replies only, counted a refusal with a condition that the bus does not know or that fits only some calls, and did not look at rules for a
  group. It reads them now, and each has a test.
- The first version left `cardwired` open with the reason that it loads nothing. That was wrong: it loads a program into the kernel. It is closed now.
- The cost for Waydroid was told too small: the menu entry itself would have failed, not only "Initialize Waydroid". Now it says what to do.
- Six lines of the list named the wrong one who decides (sensors, power profiles, the keyboard's light, the place on the map, `systemd-oomd`, KDE's file helper).
- Nothing would have noticed a Waydroid that keeps its settings elsewhere. The new build step does.
