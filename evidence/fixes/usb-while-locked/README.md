# New USB devices wait while the PC is locked (E-552; D-273; KI-320)

2026-12-23, for the version after 0.1.10.

## Why

A USB device says itself what it is, and the kernel gives it to the driver for that. The base's kernel has 349 loadable drivers that take USB devices by their kind or numbers, and `usb-storage` and `usbhid` built in. Each of them reads what the
device sends. So somebody who stands at a locked PC chooses a driver by what they plug in, and no lock screen is in between.

This way has been used. In February 2025 Amnesty International's Security Lab [described](https://securitylab.amnesty.org/latest/2025/02/cellebrite-zero-day-exploit-used-to-target-phone-of-serbian-student-activist/) how a locked Android phone
was opened with a commercial tool that pretended to be several USB devices one after the other. It used three flaws of Linux: one in the driver for cameras (CVE-2024-53104), one in the driver for sound cards (CVE-2024-53197) and one in the
code for keyboards and mice (CVE-2024-50302). The report says that there is no evidence of the same chain being made for other Linux devices. All three are repaired in 7.3.9.

The kernel's own records of published flaws, read on 2026-12-22 and sorted by the file that was repaired:

| Part of the kernel | Flaws | of them in 2026 |
|---|---|---|
| Drivers for USB devices that are no HID devices | 509 | 305 |
| HID drivers for single models (`wacom`, `hid-logitech-hidpp`, `hid-multitouch` and about 150 more) | 144 | 103 |
| What every USB keyboard and mouse needs (`hid-core`, `hid-input`, `hid-generic`, `usbhid`) | 33 | 17 |

Not each of them can be reached by plugging something in, and many are small. The numbers say where the drivers are that nobody needs at a locked PC.

GNOME can hold USB devices back while the screen is locked, with [USBGuard](https://wiki.gnome.org/Projects/GnomeShell/USB-Protection), and iPhones have [such a rule](https://support.apple.com/en-us/111806) since 2018. KDE has none; people have [asked for it](https://bugs.kde.org/show_bug.cgi?id=454479).

## What was done

`tgos-usb-while-locked.service` runs from the start. While nobody is logged in at the PC's own screen, or that screen is locked, it uses two switches of the kernel:

1. *Interface authorization* ([documentation](https://www.kernel.org/doc/html/latest/usb/authorization.html)). The kernel sees a new device and reads its description, but no driver gets it. A program that talks to a device by itself, through `/dev/bus/usb`, does not
   get it either. When somebody unlocks the PC, the device starts to work without a question.
2. `hid.ignore_special_drivers`. A new keyboard gets the kernel's plain driver, whatever model it says it is. When the PC is unlocked, the device starts again and gets the driver for its model. The switch is used only once a new HID device has come.

Three kinds of devices are not held back:

- **Keyboards, mice and other HID devices.** A person needs one to unlock the PC, and nobody can see from the outside whose it is. They are bound to `usbhid` by name. Without that, another driver that takes devices by their numbers could get them. A security key (FIDO2, U2F) is
  a HID device too.
- **Hubs.** A keyboard behind a hub would be dead otherwise.
- **What was there before.** A device goes on, or comes back and works, when the same description (without its version number) and the same serial number were at the same port while the PC was unlocked, or in the first minute after its start. Many devices leave and come back when a PC wakes up.

Nothing is held back in the first minute after the start: slow devices of the PC itself still come then. If somebody logs in and locks the screen within that minute, it holds back from then on.

To switch it off for good: `sudo systemctl mask --now tgos-usb-while-locked.service`. That also lets in what waits.

## Sleep

When a PC sleeps, some USB devices lose their power, and at the wake-up the lock screen is there. There are two ways back, and both were tried:

- The kernel finds the same device at the port and goes on with it as if nothing had happened (*USB persist*, [documentation](https://www.kernel.org/doc/html/latest/driver-api/usb/persist.html)). It is no new device then, and a file system on it stays mounted.
- The device was away for the kernel too. It then comes as a new one, and the program knows it by its description, its serial number and its port.

| Device | What happens at the wake-up | Seen |
|---|---|---|
| External disk with an open game | It goes on. If the kernel takes it for a new one, its file system is gone, as without this change, and it can be mounted again at once | small VM; @@SLEEP552@@ |
| Network adapter in a dock | It goes on | small VM, with the common driver `cdc_ether`. A real dock: **[UNTESTED]** |
| Reader that a program talks to itself, such as one for fingerprints | It goes on, and the program can have it | small VM, with a card reader; @@SLEEP552@@. A real reader for fingerprints: **[UNTESTED]** |
| Hub or dock with a keyboard behind it | It goes on | small VM |
| Bluetooth adapter, and a keyboard over it | By the same rule it goes on. Adapters that show another version number until they have got their program are known without it | **[UNTESTED]**: QEMU has no such adapter |
| Security key | It is a HID device and always works | **[UNTESTED]** with a real key |
| Screen at a dock | A screen over DisplayPort or HDMI is no USB device and is not touched. One with a USB graphics chip (DisplayLink) goes on when it was there before, and stays dark until the unlocking when it is new | **[UNTESTED]** |
| Another device at the place of one that was there | It waits | small VM; @@SLEEP552@@ |

A PC that is locked and falls asleep in the same moment may reach the program only after the wake-up. So the program does not take what it finds then for known: only what it had seen before the locking counts (UNIT).

## What this does not do

- **HID devices still reach the kernel**, with the parts that every keyboard needs. A device that says it is a keyboard can also type. The lock screen has to withstand that.
- **Three drivers take whole devices**, not their parts, and the kernel's switch does not hold them back: `apple-mfi-fastcharge`, `usbip-host` (which takes a device only when somebody has named it) and the small part of `r8152` that chooses how a network adapter by
  Realtek works. The adapter itself waits like any other. This was read in the kernel's source and not tried.
- The kernel itself still reads the description of every device, and `udev` still loads the driver's module. The module's own start runs, without a device.
- **Somebody who knows a device of the PC well** can build one with the same description and serial number and put it at that port. It then gets the drivers that the real one had, and no others.
- **Before the login.** In the first minute after a start everything is let in, and what was plugged in before the start is there already. With an encrypted disk that needs a passphrase or a PIN, a start gives nothing away.
- **PCs at whose screen nobody logs in**, such as one that is used only over the network: a new device waits until somebody does. Such a PC wants the line above that switches it off.
- **A new Bluetooth adapter** that is plugged in while the PC is locked waits, and with it a keyboard that needs it. Any USB keyboard unlocks the PC, and so does the first minute after a restart. So do smart-card readers, and controllers that are no HID devices, such as those for the Xbox.
- When a new keyboard was plugged in while the PC was locked, it is away for a moment right after the unlocking, because it starts again with the driver for its model. While the switch is on, a controller that connects over Bluetooth gets the plain driver as well, and starts again too. **[UNTESTED]** with Bluetooth.
- **Thunderbolt and PCI Express.** A device there is no USB device, and this change does not touch it. A USB controller in a Thunderbolt dock is covered: what is plugged in there waits too (UNIT).
- Whoever sets `interface_authorized_default` or `hid.ignore_special_drivers` themselves: the first is set back to 1 at each unlocking, the second is left alone.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1): a second disk and a card reader wait, a keyboard, a mouse, a hub and a keyboard behind it work, a device that was there comes back, sleep in three variants, everything works after the unlocking, and after a crash of the program | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 19 of 19 checks | [`small-vm/`](small-vm/run.py), [output](small-vm/output.txt) |
| The program's decisions, also for a crash, a new USB controller, lost news of the kernel, and a device that leaves in the middle | UNIT, with a stand-in for the kernel | `tests/test_usb_while_locked.py` |
| @@SEEN552@@ | | |

The small VM's sleep is the kernel's own test of it (`/sys/power/pm_test`): programs and devices sleep, and the processor waits for six seconds. The VM case is `a-usb-device-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py`; its sleep is the real
one (suspend-to-idle). Its devices are QEMU's. No real device was tried **[UNTESTED]**.
