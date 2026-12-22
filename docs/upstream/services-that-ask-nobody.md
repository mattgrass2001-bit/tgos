# Six projects: services of root that do things for any program without asking

**Status: drafts, not filed.** Six short reports, one for each project below. The owner decides whether, from which account and in which order. All of it stands in Fedora's or Bazzite's images today, so other people have it too. **Send them as private security reports where a
project takes those** (GitHub: the tab "Security", "Report a vulnerability"), otherwise as an issue. None of the projects' rules about texts made with an AI were looked up yet: look before filing, and say that an AI helped.

TGOS records: [KI-212](../known-issues.md), [KI-265, KI-266, KI-267](../known-issues.md), [E-488](../../evidence/fixes/ask-first/README.md), [E-489](../../evidence/fixes/open-services/README.md), [E-486](../../evidence/fixes/mainboard-bus/README.md), [E-385](../../evidence/fixes/raw-hardware/README.md).

**Look first** whether a current version still has it. The files were read in Bazzite 45.20261221 on 2026-12-22, and the steps marked "seen" were done in a VM with TGOS 0.1.8, which is made on Bazzite 45.20261207.

| For | What | Package that brings it |
|---|---|---|
| [Waydroid](#waydroid) | Its service of root starts for any program, also where nobody has set Waydroid up | `waydroid` |
| [libratbag](#libratbag) | Any account can change what a mouse's buttons type | `libratbag-ratbagd` |
| [Cardwire](#cardwire) | Any account can change which graphics cards everybody's programs see | `cardwire` |
| [Universal Blue: uupd](#universal-blue-uupd) | A program without root can switch the daily update off for good | `uupd` |
| [OpenRGB's udev rules](#openrgbs-udev-rules) | Every program of the person at the screen can write to the mainboard's service buses | `openrgb-udev-rules` |
| [Bazzite](#bazzite-a-driver-for-the-processor) | A driver that hands root the processor's registers is loaded on every PC | `ryzen_smu-akmod-modules` |

## Waydroid

> **Title:** The container service starts and works for any local program, also where Waydroid was never set up
>
> `id.waydro.Container.conf` lets every account call the service, and `id.waydro.Container.service` in `/usr/share/dbus-1/system-services` starts it on the first call. So on an installed but never initialised Waydroid any program without root gets a service that runs as
> root, takes the description of a session from its caller, and asks nobody.
>
> Seen with 1.6.3: a call from an ordinary account started `waydroid-container.service` on a PC on which `waydroid init` had never run.
>
> Two changes would help distributions that ship Waydroid by default: `ConditionPathExists=/var/lib/waydroid/waydroid.cfg` in the unit, and a question to polkit (or a look at the caller's account) before anything that uses what the caller passed.

## libratbag

> **Title:** ratbagd's bus policy lets every account write to the mouse
>
> The policy that ships with ratbagd allows every account to call it, also accounts without a login at the screen. The daemon then writes profiles into the device, with macros for its buttons, and the mouse keeps them. Another account of the PC can so decide what the
> person at the screen types with the next click.
>
> Seen with 0.18: an account outside `wheel` got an answer from the service. Nothing was written to a mouse.
>
> Could the default policy be limited to the person at the screen (`at_console`, or a question to polkit with `allow_active`)?

## Cardwire

> **Title:** Every account can change cardwired's settings
>
> The bus policy opens the settings and the calls that hide a graphics card to every account. What one account sets holds for the programs of all.
>
> Seen with 0.12.4: an account outside `wheel` changed `AutoApplyGpuState`.
>
> Reading should stay open: `cardwire list` runs at each start of Steam on Bazzite, and it needs `Manager.Status`. Changes could be left to root and `wheel`, or ask polkit. TGOS ships such a policy file ([org.opengamingcollective.cardwire.conf](../../image/files/usr/share/dbus-1/system.d/org.opengamingcollective.cardwire.conf)).

## Universal Blue: uupd

> **Title:** The polkit rule for uupd allows more than starting the update
>
> `/usr/share/polkit-1/rules.d/uupd.rules` answers yes for the units `uupd.service` and `uupd-manual.service` and does not look at the verb. So every account, a service's too, can also stop them, or set properties of the units that systemd keeps, so that the update fails at every later run.
>
> Seen in a VM with Bazzite 45.20261207 below: both without a password.
>
> The updater app needs `start` (and `ref`, when it waits). A rule that also asks for `action.lookup("verb")` to be one of the two keeps it working.

## OpenRGB's udev rules

> **Title:** 60-openrgb.rules opens all SMBus and I2C buses to every program of the session
>
> The lines for `i2c-dev` give each bus of the mainboard to the person at the screen, so to every program that they run. The descriptions of the memory modules (SPD) and voltage regulators are on these buses, not only lights. Distributions ship the rules by default,
> also where OpenRGB is not installed.
>
> Could the I2C part be a file of its own, which OpenRGB's package or its user adds, or could OpenRGB reach the buses through a helper that knows which addresses are lights?

There is a second draft for OpenRGB, about keyboards and mice: [openrgb-uaccess.md](../../evidence/input-devices-2026-12-15/upstream-drafts/openrgb-uaccess.md). One report can carry both.

## Bazzite: a driver for the processor

> **Title:** Load ryzen_smu only where something uses it
>
> `/usr/lib/modules-load.d/ryzen_smu.conf` loads the driver at each start of every PC. It lets root write any register of an AMD processor's internal network, and it does not ask the kernel's lockdown (`security_locked_down()`). With Secure Boot on, the lockdown is there to
> keep root from exactly this, and the driver is signed with a key that the kernel trusts.
>
> No program of the desktop image uses it by itself; `ryzenadj` does when somebody calls it. The images for handhelds may need it. For the others `sudo modprobe ryzen_smu`, or a `ujust` recipe, would do.
>
> A look at the lockdown in the driver itself, where it writes, would solve it for everybody ([ryzen_smu](https://github.com/amkillam/ryzen_smu)).

## Notes for the sender

- "Seen" was seen; everything else was read in the files. Nothing was tried against a real mouse, a mainboard's bus or an AMD processor.
- firewalld's own rule for desktops (`org.fedoraproject.FirewallD1.desktop.rules.choice`) lets programs of `wheel` change the firewall without a password. That is a choice of its makers and no oversight, so there is no draft for it.
- None of this gives a program from the internet anything by itself: it needs to run on the PC already.
