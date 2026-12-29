# Which drivers load while Secure Boot is off (E-923; KI-554)

2026-12-24, for version 0.9. Level: VIRTUAL, a small VM without KVM, with the base's own kernel 7.3.9 and nothing else of the system.

## What was found

A protected start has `module.sig_enforce=1`: the kernel loads only drivers whose signature it can check. The drivers in the kernel's own package pass always. The 33 that Universal Blue adds (for the Xbox wireless adapter, some steering wheels, Broadcom's Wi-Fi and
others) are signed with Universal Blue's key. The kernel gets that key from the list that shim leaves in the variable `MokListRT`, and reads the list only while Secure Boot is on. So with Secure Boot off a protected start refuses them, and no text of TGOS said so.

The lab had seen it on a whole PC with a developer build of 0.1.10, after its firmware had lost its settings: [`Failed to insert module 'hid_tmff_new': Key was rejected by service`](../lab-checks/vm/a-firmware-update-that-loses-the-settings.txt) and six more. The criterion 11.8 only said that the PC starts.

## Seen

[`drivers-vm.py`](drivers-vm.py) starts the kernel in OVMF with Secure Boot off (`SecureBoot = 0`), with Universal Blue's certificate in `MokListRT`, once with TGOS's protected words and once with the line that `tgos bootentries` makes of them for General mode ([output](small-vm.txt)).

| Driver | Protected Gaming Mode | General mode |
|---|---|---|
| `ff-memless`, `rfkill`, `cfg80211` (the kernel's own) | loaded | loaded |
| `xone_gip`, `xone_dongle` (Xbox wireless adapter) | `Key was rejected by service` | loaded |
| `wl` (Broadcom's Wi-Fi; off until `ujust configure-broadcom-wl enable`) | `Key was rejected by service` | loaded |
| `hid-tmff-new`, `hid-logitech-new` (steering wheels) | `Key was rejected by service` | loaded |
| `nct6687` (a chip on some mainboards) | `Key was rejected by service` | accepted; `No such device`, because the VM has no such chip |

## What was done

The texts that a player meets while Secure Boot is off now name it: the advice of the check SB-1, the dashboard's simple view and `tgos why`, the installer's last page, `tools/switch-from-bazzite.py`, the help page and the guide. Turning Secure Boot on is the solution, General mode the way until then. No protection was changed. `tests/test_hands_on.py` fails when one of them loses the sentence, and failed for each with its old text.

## The installer's page on a small screen

An independent review measured that the page "Secure Boot is off" ([E-137](../../../DEVELOPMENT.md)) was taller than its place before this change, and taller still with the new sentence. We then ran the page in Anaconda's own window (UNIT, on an X server without a
screen): the base's GTK 3 with `anaconda-core`, `anaconda-gui` and `anaconda-widgets` 45.30 and `python3-kickstart` 3.77 from Fedora ([`installer-page.py`](installer-page.py), [output](installer-page.txt)).

| Screen | Height of the text before | now | Its place | Before | Now |
|---|---|---|---|---|---|
| 1280x800 | 1050 | 1050 | 664 | the last lines and "Restart now" were below the edge of the screen | the page scrolls to its last line, "Restart now" stays in sight and works |
| 1366x768 | 911 | 971 | 632 | the same | the same |

At 1024x768 and 1920x1080 the text is longer than its place too, and the page scrolls. The bar at the right is always shown then ([top](installer-page-top.png), [end](installer-page-end.png)); the wheel, Page Down and End move the page. The other page, with the question about the key,
fits at 1280x800, 1366x768 and 1024x768, and has no bar. The new sentence is shorter than in the first version: at 1280x800 the text is as tall as it was without it.

Anaconda's window lays its content out twice, first without the bar at the left. The page is shorter in that moment, and GTK scrolled back each time, so that the last two lines could not be reached. The page therefore keeps the height that it has when somebody scrolls.

## Not shown

- NVIDIA's driver. Its modules have the same signature ([list](../../M4/nvidia-variant-module-signatures.txt)), and Bazzite's own recipe for Easy Anti-Cheat (`96-bazzite-anticheat.just`) warns of the same. Which picture a PC with the NVIDIA image shows then, nobody has seen.
- The devices themselves, and a real PC.
- The page in a real installer. There was no window manager, the window was given the size of the screen, and what the page asks the PC was a stand-in. No picture of the screen can hold the whole page. The page said "take a photo of this screen" when these pictures were made; since a second review it asks for photos of the whole page.
- The same VM with Secure Boot on. On the whole PC of the lab nothing failed to load when it was on again.
