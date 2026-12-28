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

`tgos-devices-while-locked.service` runs from the start. While nobody is logged in at the PC's own screen, or that screen is locked, it uses two switches of the kernel:

1. *Interface authorization* ([documentation](https://www.kernel.org/doc/html/latest/usb/authorization.html)). The kernel sees a new device and reads its description, but no driver gets it. A program that wants a device for itself, through `/dev/bus/usb`, does not
   get it either. When somebody unlocks the PC, the device starts to work without a question, and `udev` hears of it once more, as if it had come only now: some programs set a device up at that moment (`usb_modeswitch`, the printers' service). For a
   device that a program wants for itself, `udev` hears first that it went: `libusb` passes over a device that it knows, and `usbmuxd`, which talks to an iPhone, tries only once.
2. `hid.ignore_special_drivers`. A new keyboard gets the kernel's plain driver, whatever model it says it is. When the PC is unlocked, the device starts again and gets the driver for its model. The switch is used only once a new HID device has come.

Three kinds of devices are not held back:

- **Keyboards, mice and other HID devices.** A person needs one to unlock the PC, and nobody can see from the outside whose it is. They are bound to `usbhid` by name. Without that, another driver that takes devices by their numbers could get them. A security key (FIDO2, U2F) is
  a HID device too.
- **Hubs.** A keyboard behind a hub would be dead otherwise.
- **What was there before.** A device goes on, or comes back and works, when the same description (without its version number) and the same serial number were at the same port while the PC was unlocked, or in the first minute after its start. Many devices leave and come back when a PC wakes up.

Nothing is held back in the first minute after the start: slow devices of the PC itself still come then. The minute goes on in a sleep. If somebody logs in and locks the screen within that minute, it holds back from then on.

A part of a device that the administrator has switched off, by hand or with a rule of `udev`'s, stays off: the program lets each part in once.

The program writes down what it decides before it does it. If it dies, systemd starts it again, and it goes on from there: what waited still waits. systemd never gives up, and after a failure only an open screen lets everything in ([E-724](../locked-pc-moments/README.md); in the runs below it was let in after five new starts in two minutes). A shutdown lets nothing in.

To switch it off for good: `sudo systemctl mask --now tgos-devices-while-locked.service`. That also lets in what waits.

## Sleep

When a PC sleeps, some USB devices lose their power, and at the wake-up the lock screen is there. There are two ways back, and both were tried:

- The kernel finds the same device at the port and goes on with it as if nothing had happened (*USB persist*, [documentation](https://www.kernel.org/doc/html/latest/driver-api/usb/persist.html)). It is no new device then, and a file system on it stays mounted.
- The device was away for the kernel too. It then comes as a new one, and the program knows it by its description, its serial number and its port.

| Device | What happens at the wake-up | Seen |
|---|---|---|
| External disk with an open game | It goes on. If the kernel takes it for a new one, its file system is gone, as without this change, and it can be mounted again at once | small VM; a VM with the whole image |
| Network adapter in a dock | It goes on | small VM, with the common driver `cdc_ether`. A real dock: **[UNTESTED]** |
| Sound card or headset | It goes on | a VM with the whole image |
| Reader that a program talks to itself, such as one for fingerprints | It goes on, and the program can have it | small VM, with a card reader; a VM with the whole image. A real reader for fingerprints: **[UNTESTED]** |
| Hub or dock with a keyboard behind it | It goes on | small VM |
| Bluetooth adapter, and a keyboard over it | By the same rule it goes on. Its driver wants two parts of the adapter at once and gives up when it gets one; so do the network adapter's and the sound card's above, where it works. Adapters that show another version number until they have gotten their program are known without it | **[UNTESTED]**: QEMU has no such adapter |
| iPhone | Bazzite's rule sets it to no configuration whenever it comes, and `usbmuxd` chooses one, which makes its parts anew. They wait, also when the phone was there before. After the unlocking `usbmuxd` gets it | small VM, with a card reader that is treated like an iPhone; a VM with the whole image, with the base's `udev` and `libusb`. A real iPhone: **[UNTESTED]** |
| Security key | It is a HID device and always works | **[UNTESTED]** with a real key |
| Screen at a dock | A screen over DisplayPort or HDMI is no USB device and is not touched. One with a USB graphics chip (DisplayLink) goes on when it was there before, and stays dark until the unlocking when it is new | **[UNTESTED]** |
| Another device at the place of one that was there | It waits | small VM; a VM with the whole image |

A PC that is locked and falls asleep in the same moment may reach the program only after the wake-up. So the program does not take what it finds then for known: only what it had seen before the locking counts (UNIT). A new device can have its driver until then, and loses it ([D-372](../../../docs/decisions.md#d-372)).

## What this does not do

- **HID devices still reach the kernel**, with the parts that every keyboard needs. A device that says it is a keyboard can also type. The lock screen has to withstand that.
- A rule of the base's took Razer keyboards away from the plain driver, and they were dead until the unlocking. That is repaired since 2026-12-24 ([E-921](../razer-while-locked/README.md)).
- **Three drivers take whole devices**, not their parts, and the kernel's switch does not hold them back: `apple-mfi-fastcharge`, `usbip-host` (which takes a device only when somebody has named it) and the small part of `r8152` that chooses how a network adapter by
  Realtek works. The adapter itself waits like any other. This was read in the kernel's source and not tried.
- The kernel itself still reads the description of every device, and `udev` still loads the driver's module. The module's own start runs, without a device. Root, and a program that may open the device's file, can still send some requests to a device that waits (the kernel checks only those that go to a part of
  it).
- **Somebody who knows a device of the PC well** can build one with the same description and serial number and put it at that port. It then gets the drivers that the real one had, and no others.
- **Before the login.** In the first minute after a start everything is let in, and what was plugged in before the start is there already. With an encrypted disk that needs a passphrase or a PIN, a start gives nothing away.
- **PCs at whose screen nobody logs in**, such as one that is used only over the network: a new device waits until somebody does. Such a PC wants the line above that switches it off.
- **A new Bluetooth adapter** that is plugged in while the PC is locked waits, and with it a keyboard that needs it. Any USB keyboard unlocks the PC, and so does the first minute after a restart. So do smart-card readers, and controllers that are no HID devices, such as those for the Xbox.
- When a new keyboard was plugged in while the PC was locked, it is away for a moment right after the unlocking, because it starts again with the driver for its model. While the switch is on, a controller that connects over Bluetooth, or a mouse that connects through a wireless receiver, gets the plain driver as well. It starts again too. A few drivers choose their
  devices by what these can do, not by their numbers; such a device finds its own driver only when it connects again. **[UNTESTED]** with Bluetooth and with receivers.
- **A device that starts again under another number in the middle of a firmware update**, while the screen locks itself, waits like any other new one. The update then fails or stands still until the unlocking **[UNTESTED]**.
- **Thunderbolt and PCI Express.** A device there is no USB device, and this change does not touch it. [E-553](../pci-while-locked/README.md) does, with the same program, which is called `tgos-devices-while-locked` since then. A USB controller in a Thunderbolt dock is covered: what is plugged in there waits too (UNIT).
- **The first two seconds after an unlocking.** The program tells `udev` of the devices then. If the PC is locked again within that time, what is plugged in before the program has noticed still gets its driver.
- When a device that waited, or came back, has a part that no driver of the kernel took, Plasma may say after the unlocking that it was disconnected and connected **[UNTESTED]**.
- Whoever sets `interface_authorized_default` or `hid.ignore_special_drivers` themselves: the first is set back to 1 at each unlocking, the second is left alone.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1): a second disk and a card reader wait; a keyboard, a mouse, a hub and a keyboard behind it work; a disk and a network adapter that were there come back; a device whose parts are made anew works again; one that is treated like an iPhone waits, and its program gets it after the unlocking; sleep in three variants; everything works after the unlocking; the program is killed, and what waited still waits; it is stopped, and everything works | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 28 of 28 checks | [`small-vm/`](small-vm/run.py), [output](small-vm/output.txt) |
| The program's decisions, also for a new USB controller, lost news of the kernel, a device that leaves in the middle, a rule of `udev`'s that switches a part off, and an end of the program at each single thing that it writes to the kernel, while the PC is locked and in the middle of the unlocking. By chance, on 80 stand-ins for a PC in each run of the tests and on 1,000 once, devices leave, come back, are changed for others and are new between any two writes: no new one works while the PC is locked, and none is dead after the unlocking | UNIT, with a stand-in for the kernel. Each simple statement of the program was taken away once: the tests notice all of them but messages, and lines that change nothing that can be seen | `tests/test_devices_while_locked.py` |
| The whole image in a VM, with Plasma's login and lock screen, `logind`, `udev` and a sleep: what waits, what works, what comes back, the keyboard's two drivers, the imitated iPhone, a program that dies once and for good, and the help's way to switch it off | VIRTUAL: 42 of 42 checks. The published 0.1.9 fails 7 of an earlier form of the case, as expected: there every device works at the lock screen | [this build](vm/this-build.txt), [0.1.9](vm/published-0.1.9.txt) | | |

The small VM's sleep is the kernel's own test of it (`/sys/power/pm_test`): programs and devices sleep, and the processor waits for six seconds. The VM case is `a-usb-device-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py`; its sleep is the real
one (suspend-to-idle). Its devices are QEMU's. No real device was tried **[UNTESTED]**.

## Review

An independent reviewer read the change, the kernel's source and the base's rules, ran the small VM and planted 21 faults. The first version did not hold:

- **A device whose driver wants two parts at once did not come back.** The program let in one part and asked for its driver before the other part was let in. The driver gave up, and the device stayed dead, also after the unlocking. The reviewer saw it with the network adapter in the small VM and read the same in
  `btusb`: after a sleep in which the Bluetooth adapter loses its power, somebody whose only keyboard is wireless would have been locked out. Now all parts are let in first, and each part without a driver is asked for again. The small VM, the VM case and a unit test have it.
- **Programs that set a device up when it comes** never heard of it after the unlocking. `udev` is told now.
- **When the program died while the PC was locked, everything was let in**, and the next minute was open too. Now it goes on from what it wrote down.
- **When it died in the middle of a look**, a switch of the kernel could stay on for good. The unit tests end it at each write now.
- The HID switch, a device that waits, and the shutdown were described more strongly than they are. The texts say it now.

The rewritten program was reviewed three times more, by readers who had not written it. Apart from the kinds that are let in on purpose, none of them found a way for a new device to a driver while the PC is locked. What they found was in the other direction, devices that should work and did not:

- **An iPhone that waited stayed dead until it was plugged in again.** `usbmuxd` had tried to take it and does not try again. `udev` is told now that such a device went and came.
- **A device whose parts are made anew under the same name**, because a program chose another configuration, stayed off. The program knows each part by the number of its folder in `/sys` now, which the kernel gives only once.
- **Parts that the kernel had begun to make before the unlocking**, and that appeared more than 0.2 seconds after it, stayed off. For 30 seconds after an unlocking the program lets such parts in now.
- **The repair of these brought a loop.** With a rule of `udev`'s that switches a part off, the program and the rule did and undid it without end while the PC was locked. Now each part is let in once.
- **The repair of that forgot a device** that left and returned in the second in which another one was let in. The program reads the numbers before it lets anything in now, and the test with devices that come and go by chance was written for it. It fails on the version before.
- **An end of the program in one certain second of the unlocking** lost an iPhone. It writes down first which devices it lets in.
- A known keyboard that came back turned the switch for the plain driver off for a moment, in which a strange one could have gotten a driver for its model. It gets the plain driver too now.
- With the PC unlocked, stopping the service switched on what the administrator had switched off.

The first run in a VM found one more: `systemctl mask --now`, the way to switch it off that the help names, did not let in what waited. systemd forgets a unit's commands when it is masked, before it stops it. The program does this itself now when it is stopped ([first run](vm/first-version.txt)). In the run of the [second version](vm/second-version.txt), which slept for real, 31 of 33 checks passed. Both failures were mistakes of the case: it wrote a rule for `udev` into a folder that was not there, and took error messages of `systemctl` for its answer.
