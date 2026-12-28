# Settings that are on by themselves (E-1090 to E-1093)

Which settings of the base and of TGOS are off on a new PC, which of them TGOS now turns on, and how we checked that a choice stays a choice. For players: [Settings that are on by themselves, and settings that stay off](../../../docs/tweaks.md).
Decisions: [D-550](../../../docs/decisions.md#d-550) (FSR 4), [D-551](../../../docs/decisions.md#d-551) (stars for a password), [D-552](../../../docs/decisions.md#d-552) (three drivers, one board), [D-553](../../../docs/decisions.md#d-553) (the rule).

**Level: UNIT.** The base's own programs ran on made-up hardware in the unpacked base. **No Radeon RX 9000, Broadcom card, MediaTek adapter, Logitech wheel or Gigabyte board was tried**, and no game ran.

## What was read (E-1090)

[settings.md](settings.md) has 192 entries: what each does, its state on a new PC, and why it is on or off. They come from four readings of the unpacked base (Bazzite 45.20261221, kernel 7.3.9), each of one area, and of the sources of the
programs behind the switches. Two second readings tried to refute every proposal to turn something on, and every "stays off" with a doubt; a third looked for what the four had missed. They changed this:

- **Num Lock** was to come on and stays off: with Apple's wireless keyboards nobody could type a password at the sign-in.
- **Sound that never sleeps on one System76 laptop** was to come on and stays off: the model cannot be told apart for certain.
- **Broadcom:** the first draft took the driver's name out of the base's list. Four chips are known to that driver and to Broadcom's own, so somebody who had chosen Broadcom's would have had both. Now a rule of udev loads it, and not where that choice was made.
- **Stars for a password:** the file needs the same mode as the one that Bazzite's switch writes (0644), or a PC that had it on would count a changed setting (K-14).
- **Two more gaps**, both a list that keeps a driver from loading: MediaTek's USB adapters and older Logitech wheels (the open part of [KI-26](../../../docs/known-issues.md)).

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

[`on-the-base.txt`](on-the-base.txt) is the output: 96 checks, all as expected, first with the base alone and then with TGOS's files in it.

- **FSR 4** ([`fsr4.sh`](fsr4.sh)): systemd's own generators put the variables together for a sign-in, with made-up cards in `/sys`. On for RX 9000 cards, also beside a second card; not set for others. `ujust global-fsr4 disable` leaves it off, where Bazzite's recipe deleted its file; on an RX 7900 XTX it leaves nothing behind, as before. A choice from before stays, whatever it is, also in a file that the switch does not know.
- **A password in a terminal** ([`the-rest.sh`](the-rest.sh), [`type-a-password.py`](type-a-password.py)): `sudo` shows 18 stars for 18 characters and accepts them. Bazzite's switch turns it off and on, and its file is the same as TGOS's.
- **Drivers:** the base's `udevadm test` reads TGOS's rules for made-up devices, and its `modprobe` says what would be loaded. The Broadcom cards, all 12 MediaTek adapters and all 28 Logitech numbers have no driver in the base and get theirs with the rules. An Intel card, a network card for a cable, the Xbox dongle, a G920 and a G923 are as before. With
  Broadcom's own driver chosen, with the line against `hid-logitech-new` taken out, or with a line of one's own against the driver, TGOS's rule does nothing.
- **The port above an NVMe disk:** the rule writes "disabled" on a B550 and an A520 board by Gigabyte, and nothing on a B650, on another maker's B550, above a network card, where it is off already, or beside the unit from the Arch wiki.

`udevadm test` starts no program and takes the answer for a yes, so [`answer-the-questions.py`](answer-the-questions.py) asks the questions of the rules first and puts the answers in their place.

## On a whole PC (E-1093)

The case `the-settings-that-are-on-by-default` of `lab/edge-cases.py`: a PC with an older version, on which some things were chosen, takes this one, and then another. The PC's own udev and kernel meet hardware that is made up as far as a VM can have it.

## The tests against the old files

Each changed file was put back to its old state alone (or taken away, where it is new), and `tests/test_fsr4_default.py` and `tests/test_tweaks_on_by_default.py` ran again. Each time some of the 93 tests failed or did not start:

| File put back | Failed |
|---|---|
| `image/build/build.sh` | 1, and one file of tests does not start |
| `image/build/fsr4-default.py` | 6, and 11 errors |
| `20-tgos-upscaling` | 23, and 11 errors |
| `enable-pwfeedback` | 2 |
| `72-tgos-broadcom-wifi.rules` | 9 |
| `72-tgos-mediatek-wifi.rules` | 8 |
| `72-tgos-logitech-wheels.rules` | 15 |
| `72-tgos-disk-wakes-nothing.rules` | 11 |

## What was not shown

- That a game draws with FSR 4 on an RX 9000 card, and what it costs there.
- Any of the drivers with a real device: a connection over Wi-Fi, force feedback, and an adapter beside an Xbox dongle. For Broadcom see [KI-702](../../../docs/known-issues.md): these cards can refuse a sleep.
- That a Gigabyte board stays asleep.
