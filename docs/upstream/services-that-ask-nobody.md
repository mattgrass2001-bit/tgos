# Six projects: services of root that do things for any program without asking

**Status: drafts, not filed.** Six short reports, one for each project below. The maintainer decides whether, from which account and in which order. All of it stands in Bazzite's image today, so other people have it too.

**How to send them.** They are about security, so a private way is the polite one: on GitHub the tab "Security", then "Report a vulnerability", where a project has switched it on; on GitLab (OpenRGB) an issue with the mark "confidential". Whether each project has such a way, and what it says about texts made
with an AI, was not looked up: look before filing, and say that an AI helped. The same things already stand in TGOS's public list of [known issues](../known-issues.md) (KI-212, KI-265, KI-266, KI-267), in words and without steps. Each report should say so.

TGOS's records: [E-488](../../evidence/fixes/ask-first/README.md), [E-489](../../evidence/fixes/open-services/README.md), [E-486](../../evidence/fixes/mainboard-bus/README.md), [E-385](../../evidence/fixes/raw-hardware/README.md).

**Look first** whether a current version still has it. The files were read in Bazzite 45.20261221 on 2026-12-22, and what is marked "seen" was done in a VM with TGOS 0.1.8, which is made on Bazzite 45.20261207.

| For | What | Package that brings it |
|---|---|---|
| [Waydroid](#waydroid) | Its service of root starts for any program, also where nobody has set Waydroid up | `waydroid` |
| [libratbag](#libratbag) | Any account can change what a mouse's buttons type | `libratbag-ratbagd` |
| [Cardwire](#cardwire) | Any account can change which graphics cards everybody's programs see | `cardwire` |
| [Universal Blue: uupd](#universal-blue-uupd) | A program without root can switch the daily update off for good | `uupd` |
| [OpenRGB](#openrgbs-udev-rules) | Every program of the person at the screen can write to the mainboard's service buses | `openrgb-udev-rules` |
| [Bazzite](#bazzite-a-driver-for-the-processor) | A driver that hands root the processor's registers is loaded on every PC | `ryzen_smu-akmod-modules` |

## Waydroid

> **Title:** The container service starts for any local program, also before Waydroid is set up
>
> `id.waydro.Container.conf` lets every account call the service, and the bus starts it on the first call. Some distributions install Waydroid by default, so there any program without root can start a service of root on a PC whose owner has never used Waydroid.
>
> Seen with 1.6.3: a call from an ordinary account started `waydroid-container.service` on a PC on which Waydroid had never been set up. (It answered that Waydroid is not initialized.)
>
> `Start` compares the caller with the session, and `Init` asks polkit when the images come from another channel. These have no check of the caller: `Stop`, `Freeze`, `Unfreeze`, `GetSession`, `Cancel`, and `Init` with the default channels, which downloads and installs the images.
>
> Could these also look at the caller, or ask polkit? For distributions that install Waydroid by default, a way to keep the service off until somebody wants it would help as well. We use `ConditionPathExists=/var/lib/waydroid/waydroid.cfg` in a drop-in. It has a price: your
> window for the first set-up works through the service and then cannot, so the set-up has to be done in a terminal.

## libratbag

> **Title:** ratbagd's bus policy lets every account write to the mouse
>
> The policy that ships with ratbagd allows every account to call it, also accounts that are not logged in at the screen. The daemon then writes profiles into the device, with macros for its buttons, and the mouse keeps them. So another account of the PC can decide what the person
> at the screen types with the next click.
>
> Seen with 0.18: an account outside `wheel` got an answer from the service. Nothing was written to a mouse.
>
> Could changes ask polkit, with `allow_active` set to yes, so that the person at the screen notices nothing?

## Cardwire

> **Title:** Every account can change cardwired's settings
>
> The bus policy opens the settings and the calls that hide a graphics card to every account. What one account sets holds for the programs of all.
>
> Seen with 0.12.4: an account outside `wheel` changed `AutoApplyGpuState`.
>
> Reading should stay open: `cardwire list` runs at each start of Steam on Bazzite, and it needs `Manager.Status`. Changes could be left to root and `wheel`, or ask polkit. TGOS ships such a policy file:
> https://github.com/mattgrass2001-bit/tgos/tree/dev/image/files/usr/share/dbus-1/system.d

(The address works once the change is on `dev`.)

## Universal Blue: uupd

> **Title:** The polkit rule for uupd allows more than starting the update
>
> `/usr/share/polkit-1/rules.d/uupd.rules` answers yes for the units `uupd.service` and `uupd-manual.service` and does not look at the verb. So every account, a service's too, can also stop them, or set properties of the units that systemd keeps, so that the update fails at every later run.
>
> Seen in a VM on Bazzite 45.20261207: both without a password.
>
> The updater app needs `start` (and `ref`, when it waits). A rule that also asks for `action.lookup("verb")` to be one of the two keeps it working.

## OpenRGB's udev rules

> **Title:** 60-openrgb.rules opens all SMBus and I2C buses to every program of the session
>
> The line for `i2c-dev` (`KERNEL=="i2c-[0-99]*", TAG+="uaccess"`) gives each bus of the mainboard to the person at the screen, so to every program that they run. The descriptions of the memory modules (SPD) and voltage regulators are on these buses, not only lights. Bazzite installs the rules
> on every PC, also where OpenRGB is not installed.
>
> Could the I2C part be a file of its own, which OpenRGB's package or its user adds, or could OpenRGB reach the buses through a helper that knows which addresses are lights?

**Read [#5516](https://gitlab.com/CalcProgrammer1/OpenRGB/-/work_items/5516) first** (closed on 2026-09-03; about the same lines) and name it in the report. There is a second draft for OpenRGB, about keyboards and mice: [openrgb-uaccess.md](../../evidence/input-devices-2026-12-15/upstream-drafts/openrgb-uaccess.md). One report can carry both.

## Bazzite: a driver for the processor

> **Title:** Load ryzen_smu only where something uses it
>
> `/usr/lib/modules-load.d/ryzen_smu.conf` loads the driver at each start of every PC. It lets root write any register of an AMD processor's internal network, and it does not ask the kernel's lockdown (`security_locked_down()`). Where the PC's owner has turned the lockdown on, which `ujust check-anticheat --set-kargs`
> does, the lockdown is there to keep root from this, and the driver is signed with a key that the kernel trusts.
>
> We know that handhelds need it for `ryzenadj`, and that the lockdown is off by default for the same reason. On the desktop images nothing uses it by itself. Could it be loaded there only on demand, with `sudo modprobe ryzen_smu` or a `ujust` recipe, or could the anti-cheat recipe also keep it from loading?
>
> A look at the lockdown in the driver itself, where it writes, would solve it for everybody ([ryzen_smu](https://github.com/amkillam/ryzen_smu)).

## Notes for the sender

- "Seen" was seen; everything else was read in the files. Nothing was tried against a real mouse, a mainboard's bus or an AMD processor.
- firewalld's own rule for desktops (`org.fedoraproject.FirewallD1.desktop.rules.choice`) lets programs of `wheel` change the firewall without a password. That is a choice of its makers and no oversight, so there is no draft for it.
- None of this gives a program from the internet anything by itself: it needs to run on the PC already.
