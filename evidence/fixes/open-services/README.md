# Services of root that ask nobody (E-489; D-240; KI-267)

2026-12-22, for the version after 0.1.9.

E-488 read what polkit answers without a password. A service of root can also answer without asking polkit at all. Then only the bus's policy files say who may call it. Here every name on the system bus of Bazzite 45.20261221 was read: which
ones an ordinary program may ask for more than reading, and who decides there. There are 72 besides the two below, and [the list](../../../image/build/bus-answers.txt) names them all, by who decides.

## What was found

| Service | Who may call it | What it does for them |
|---|---|---|
| Waydroid's (`waydroid-container.service`, Waydroid 1.6.3), for Android apps | every program of every account, a service without a login too. The bus starts it when somebody calls | It runs as root. Without a password it loads Android's images from Waydroid's own servers into `/var` (for another source it asks polkit). After that it builds the container, with its folders, from what the caller tells it. **It does this on every PC, also where nobody has ever wanted Android apps** |
| `ratbagd` 0.18, for the settings of mice (the program Piper) | the same | It writes into the mouse what its buttons do, rows of keys too, and the mouse keeps it. TGOS closed the same door for `input-remapper` in [D-076](../../../docs/decisions.md#d-076) |
| `cardwired`, for PCs with two graphics cards | the same | which card programs may use, and its own settings. Left as it is; the service is shut in by systemd's settings, and it does not type or load anything |

Both files are also in the base of 0.1.8 (`waydroid` and `libratbag-ratbagd` stand in [its package list](../../M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)).

## What was done

- **Waydroid's service runs only on a PC whose owner has set Waydroid up**: a drop-in with `ConditionPathExists=/var/lib/waydroid/waydroid.cfg`. Root writes this file when Waydroid is set up with `ujust configure-waydroid`, which asks for the
  password. From then on the service works as before, for every program.
- **Only root and the group `wheel` may call `ratbagd`**, by a file that replaces its own, as for `input-remapper`.
- **The build stops at a new service of this kind.** `image/build/dbus-check.py` reads the bus's whole configuration and stops if a program may ask a name for more than reading, and the name does not stand in the list.

## Seen

| What | Level | How |
|---|---|---|
| With TGOS's files the check passes; it stops at `ratbagd`'s own file, at 5 other ways to open or break it, and at 7 kinds of new names, and passes 8 harmless ones | UNIT | `tests/test_open_services.py` |
| The check passes the real bus configuration of the base with TGOS's two files, and stops without them | by hand, 2026-12-22 | `dbus-check.py --root` on the unpacked base |
| A whole PC | @@VM489@@ | the VM case `services-of-root-that-ask-nobody` |

Not shown: Waydroid itself after the change, Piper, a mouse with such settings.

## What it costs

- "Initialize Waydroid", an entry in the menu of Waydroid's icon, does its work through the service, so it fails before `ujust configure-waydroid`. Bazzite's guide names only the `ujust` command.
- A second account that should use Piper has to be in `wheel`.

## What stays open

- On a PC with Waydroid every program can still call its service.
- Programs of the administrator can still call `ratbagd` and `input-remapper`, and they may type through `/dev/uinput` anyway, which Steam needs.
- The list says who decides, not that each service does it right. It was read from the policy files, the programs' own words and, for Waydroid, its source.
- Nothing was reported to Bazzite, Waydroid or libratbag.
