# Settings that are on by themselves (E-1090 to E-1093)

Which settings of the base and of TGOS are off on a new PC, which of them TGOS now turns on, and how we checked that a choice stays a choice. For players: [Settings that are on by themselves, and settings that stay off](../../../docs/tweaks.md).
Decisions: [D-550](../../../docs/decisions.md#d-550) (FSR 4), [D-551](../../../docs/decisions.md#d-551) (stars for a password), [D-552](../../../docs/decisions.md#d-552) (two drivers, one board), [D-553](../../../docs/decisions.md#d-553) (the rule).

**Level: UNIT**, and VIRTUAL for [a whole PC](#on-a-whole-pc-e-1093). The base's own programs ran on made-up hardware in the unpacked base. What a real PC showed is [below](#on-a-real-pc-e-1093). **No Broadcom card, MediaTek adapter or Gigabyte board was tried**, and no game ran.

## What was read (E-1090)

[settings.md](settings.md) has 192 entries: what each does, its state on a new PC, and why it is on or off. They come from four readings of the unpacked base (Bazzite 45.20261221, kernel 7.3.9), each of one area, and of the sources of the
programs behind the switches. Two second readings tried to refute every proposal to turn something on, and every "stays off" with a doubt; a third looked for what the four had missed. They changed this:

- **Num Lock** was to come on and stays off: with Apple's wireless keyboards nobody could type a password at the sign-in.
- **Sound that never sleeps on one System76 laptop** was to come on and stays off: the model cannot be told apart for certain.
- **Broadcom:** the first draft took the driver's name out of the base's list. Four chips are known to that driver and to Broadcom's own, so somebody who had chosen Broadcom's would have had both. Now a rule of udev loads it, and not where that choice was made.
- **Stars for a password:** the file needs the same mode as the one that Bazzite's switch writes (0644), or a PC that had it on would count a changed setting (K-14).
- **One more gap**, a list that keeps a driver from loading: MediaTek's USB adapters. A second one, for older Logitech wheels, [was none](#a-rule-that-did-nothing).

## What turns FSR 4 on

Read on 2026-12-28 in the scripts of Valve's Proton 9, 10, 11, Experimental and Bleeding Edge, GE-Proton 10-25 to 11-17, Proton-EM and Proton-CachyOS, and in Wine's `amdxc64` of Valve's branches:

- `PROTON_FSR4_UPGRADE=1` is read by GE-Proton and Proton-EM. They fetch AMD's file (66 MB) and give it to games with FSR 3.1. Proton-CachyOS does it by itself for RX 6000 and newer.
- Valve's Proton does not know that name. It has `FSR4_UPGRADE`, and on RX 9000 cards that makes a game show "FSR 4.1.1" and draw with FSR 3, because `amdxc64` lacks the functions of these cards ([the proposed repair](https://github.com/ValveSoftware/wine/pull/387), open). So TGOS sets only the first name ([KI-700](../../../docs/known-issues.md)).
- One report of heavy stutter with it on an RX 9070, in one game ([GE-Proton 418](https://github.com/GloriousEggroll/proton-ge-custom/issues/418), [KI-701](../../../docs/known-issues.md)).

## What ran in the base (E-1091, E-1092)

```sh
python3 -I tools/unpack-base.py /some/folder        # once: 11 GB
sudo evidence/fixes/tweaks-on-by-default/on-the-base.sh /some/folder
```

[`on-the-base-2.txt`](on-the-base-2.txt) is the output of 2026-12-29: 97 checks, all as expected, first with the base alone and then with TGOS's files in it. [`on-the-base.txt`](on-the-base.txt) is the one of the day before, with a rule for Logitech wheels that [is gone](#a-rule-that-did-nothing) (96 checks).

- **FSR 4** ([`fsr4.sh`](fsr4.sh)): systemd's own generators put the variables together for a sign-in, with made-up cards in `/sys`. On for RX 9000 cards, also beside a second card; not set for others. `ujust global-fsr4 disable` leaves it off, where Bazzite's recipe deleted its file; on an RX 7900 XTX it leaves nothing behind, as before. A choice from before stays, whatever it is, also in a file that the switch does not know.
- **A password in a terminal** ([`the-rest.sh`](the-rest.sh), [`type-a-password.py`](type-a-password.py)): `sudo` shows 18 stars for 18 characters and accepts them. Bazzite's switch turns it off and on, and its file is the same as TGOS's. With the stars, a wrong letter such as ö needs two presses of Backspace, and Ctrl+W no longer clears the line; Ctrl+U does.
- **Drivers:** the base's `udevadm test` reads TGOS's rules for made-up devices, and its `modprobe` says what would be loaded. The Broadcom cards and all 12 MediaTek adapters have no driver in the base and get theirs with the rules. An Intel card, a network card for a cable and the Xbox dongle are as before. With
  Broadcom's own driver chosen, or with a line of one's own against the driver, TGOS's rule does nothing.
- **The port above an NVMe disk:** the rule writes "disabled" on a B550 and an A520 board by Gigabyte, and nothing on a B650, on another maker's B550, above a network card, where it is off already, or beside the unit from the Arch wiki or one that starts a script with such a name.

`udevadm test` starts no program and takes the answer for a yes, so [`answer-the-questions.py`](answer-the-questions.py) asks the questions of the rules first and puts the answers in their place.

## On a whole PC (E-1093)

The case `the-settings-that-are-on-by-default` of `lab/edge-cases.py`: a PC with an older version, on which some things were chosen, takes this one, and then another. The PC's own udev and kernel meet hardware that is made up as far as a VM can have it.

It ran once, on 2026-12-29, from 0.1.10 to the state of `dev` with all of these settings and then to the next version ([output](whole-pc.txt), VIRTUAL). 17 checks passed, one failed:

- **The new version:** a fixed version of FSR 4, Broadcom's own driver and a unit against the wake had been chosen under 0.1.10 and stayed. The stars and the driver for MediaTek's adapter were new.
- **Nothing chosen but a line against `mt76x2u`:** FSR 4 was on, `brcmfmac` was loaded, `mt76x2u` was not. This check failed all the same, for two reasons. It expected `hid_logitech`, but `hid_logitech_new` was there ([why](#a-rule-that-did-nothing)). And it expected that the port of the NVMe disk may no longer wake the PC, but the VM had no mainboard in its firmware's list, so the rule for Gigabyte's boards had nothing to act on.
- **Everything turned off, then the next update:** all of it stayed off.

The case has a board now, which the kernel reads in a small VM, and expects the right driver for wheels. It has not run again since.

## On a real PC (E-1093)

The development PC has a Radeon RX 9000 card, and somebody had chosen a fixed version of FSR 4 there before. It took the developer build `dev-g598eb3a`, the first one with these settings, as an update. Read on 2026-12-29 at 03:24 UTC, without changing anything (PHYSICAL):

- `PROTON_FSR4_UPGRADE` is the value that the person had chosen. TGOS's generator says `1` there, and the file in `environment.d` counts before it, as D-550 intends.
- `/etc/sudoers.d/enable-pwfeedback` is there (root, 0644), and `sudo` uses it. `visudo -c` without a file name ends with 1, "bad permissions, should be mode 0440". The base's own `visudo` says the same about the file that Bazzite's switch writes; `visudo -cf /etc/sudoers`, which the build runs, finds nothing wrong.
- No line of `systemd-udevd` or `modprobe` in the log of this start names one of TGOS's rules or their drivers. The PC has none of these devices.
- `systemd-modules-load` said "Inserted module 'hid_logitech_new'", in this start and in the four before it.

## A rule that did nothing

The last line did not fit. Until then this page said that 28 older Logitech wheels, joysticks and pads had no driver at all, because the base has a list against each of the two that know them. A third rule loaded the kernel's `hid-logitech` for them.

Both lists are there, but one is in `/etc/modprobe.d`. The initramfs, which is built for every PC, has the lists of `/usr/lib` and none of `/etc`. It also has `/usr/lib/modules-load.d/new-lg4ff.conf`, so it loads `hid-logitech-new` 1.7 seconds after the kernel, before the system with the list against it is there. The log of a VM with 0.1.9 shows the same,
between "Running in initrd" and "Switching root" ([B-journal.txt](../verity-pacing/vm-update-path/B-journal.txt), lines 582, 653 and 913). `hid-logitech-new` knows all 28 numbers. TGOS's rule asked first whether that driver is loaded, found it at every start, and did nothing.

So the rule is gone. `the-rest.sh` now reads the base's initramfs instead, and the build stops when one of the two files behind this changes. The checks of the day before had asked `modprobe` in the unpacked base, which knows nothing of the initramfs. The two drivers for Wi-Fi are not affected: neither they nor `wl` are in the initramfs.

Whether a real wheel works with it was not tried.

## What a review found

A second review read the change, ran it, and tried to break it before it was merged. The findings that changed it:

- **A repair of one's own was undone.** The unit in the Arch wiki against the wake turns the switch of `/proc/acpi/wakeup` around at each start. After TGOS's rule it would have let the port wake the PC again. The rule now leaves the port alone where a file of one's own names that switch.
- **A line of one's own against a driver was ignored**, because `modprobe` loads a driver that is asked for by name. Each rule now looks for such a line.
- **A change of the FSR 4 model turned FSR 4 on again** for somebody who had turned it off in another file. The default is now only in the answer of the switch, and not in what it writes.
- **"Off" wrote a 0 on every card.** It does so now only where TGOS has turned FSR 4 on.
- **Ten changes that no test noticed**, among them numbers left out of a rule. The tests now have every number.

## What the edge-case round found

The round of 2026-12-29 looked at these settings in the finished developer build. It found the rule for Logitech wheels too, by reading the initramfs. The other finds that changed something, all small:

- **An "off" for FSR 4 was lost** when somebody chose it a second time while a card in a case of its own was unplugged: the switch deleted its file. A `0` that is there stays now.
- **`modprobe.blacklist=` on the kernel's command line had no effect** for the two Wi-Fi drivers. The rules ask for it now.
- **A script in `/usr/local/bin` against the wake was found only at the first start after an update.** `/usr/local` is in `/var`, which other starts mount after udev has seen the disk. Now the unit that starts the script counts, by the names in its command.
- **Words:** Setup Portal said "Turn FSR 4 Off" also on cards where a version of Proton turns it on by itself; it says "Turn the FSR 4 Setting Off" now. [The page](../../../docs/tweaks.md#fsr-4) names the launch option for one game, and the PC with two Radeon cards. The guide says how to correct a letter such as ö, and where a password shows nothing.

## The tests against the old files

Each changed file was put back to its old state alone (or taken away, where it is new), and `tests/test_fsr4_default.py` and `tests/test_tweaks_on_by_default.py` ran again. Each time some of the 101 tests of 2026-12-28 failed or did not start:

| File put back | Failed |
|---|---|
| `image/build/build.sh` | 1, and one file of tests does not start |
| `image/build/fsr4-default.py` | 8, and 14 errors |
| `20-tgos-upscaling` | 26, and 14 errors |
| `enable-pwfeedback` | 2 |
| `72-tgos-broadcom-wifi.rules` | 14 |
| `72-tgos-mediatek-wifi.rules` | 5 |
| `72-tgos-disk-wakes-nothing.rules` | 20 |

18 changes of single lines, the ones that the review had found among them, were tried the same way. 17 failed a test, and the last one got a test of its own (102 now).

## What was not shown

- That a game draws with FSR 4 on an RX 9000 card, and what it costs there.
- Either of the drivers with a real device: a connection over Wi-Fi, and an adapter beside an Xbox dongle. For Broadcom see [KI-702](../../../docs/known-issues.md): these cards can refuse a sleep.
- That a Gigabyte board stays asleep, and that its rule acts on a whole PC.
