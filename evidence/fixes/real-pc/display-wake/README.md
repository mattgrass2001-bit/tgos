# The screen that never came back after the monitor was off (E-120, KI-80, D-055)

**Seen on:** the development PC, TGOS 0.1.7, kernel `7.3.5-ogc3.1.fc45`, Gigabyte Z890 EAGLE WIFI7 with BIOS F21, the
processor's Intel graphics enabled (`0000:00:02.0`, `i915`) and a Radeon RX 9070 XT (`0000:03:00.0`, `amdgpu`) that
drives the only monitor over DisplayPort. Read on 2026-12-15 from the PC's journal, without root.

## What the owner saw

When the monitor slept, or its cable was out, for a long time, the screen never came back. Only a hard reset helped.

## What the journal shows

Every start, amdgpu chooses ATPX for the card's runtime power management ([on-the-pc.txt](on-the-pc.txt)):

```
amdgpu: vga_switcheroo: detected switching method \_SB_.PC00.GFX0.ATPX handle
amdgpu: ATPX version 1, functions 0x000000bf
amdgpu 0000:03:00.0: Using ATPX for runtime pm
```

ATPX is AMD PowerXpress: a laptop's ACPI method that switches the power of the discrete graphics chip. amdgpu takes it
when the PC has exactly two display devices, one of them has an ATPX method (here the Intel graphics' node `GFX0`), and
the method says it can switch power (bit 1 of `0xbf`). Nothing in the kernel asks whether the PC is a laptop.

In 2 of the 10 starts in the journal (2026-12-10 to 2026-12-14) the card reached its first runtime power-down. Both
times it never came back ([kernel-log-failures.txt](kernel-log-failures.txt)):

| Start | Power-down | What came before it | Wake | Until the end of the start |
|---|---|---|---|---|
| boot -2 | 2026-12-13 23:07:35 CST | the screen was off; a program's work on the card had ended | 18 s later | 25 failed resumes from 23:07:58 to 00:10:24 (26 failed `PEGP._ON` calls); the journal ends there, at the hard reset |
| boot -1 | 2026-12-14 00:40:18 CST | the monitor dropped its connection at 00:40:12 (powerdevil, plasmashell) | 4 min 28 s later | 466 failed resumes from 00:44:51 to 01:19:12, then no more tries; the PC ran on without a screen until a hard reset (last entry 08:33) |

At the power-down the BIOS's ATPX method stops:

```
ACPI BIOS Error (bug): Could not resolve symbol [\_SB.PC00.PEG0.PEGP._OFF], AE_NOT_FOUND
ACPI Error: Aborting method \_SB.PC00.GFX0.ATPX due to previous error (AE_NOT_FOUND)
```

The board has no `\_SB.PC00.PEG0`: the card's slot is the root port `\_SB_.PC00.RP01` (`0000:00:06.0`), with the card's
own switch at `RP01.PXSX`. At the wake the link between the card's switch and its graphics function does not come up,
the power-on method fails the same way, and amdgpu's resume times out:

```
pcieport 0000:02:00.0: broken device, retraining non-functional downstream link at 2.5GT/s
pcieport 0000:02:00.0: retraining failed
pcieport 0000:02:00.0: Data Link Layer Link Active not set in 100 msec
ACPI BIOS Error (bug): Could not resolve symbol [\_SB.PC00.PEG0.PEGP._ON], AE_NOT_FOUND
amdgpu 0000:03:00.0: resume of IP block <gfx_v12_0> failed -110
```

## Why, as read in the kernel's source (THEORETICAL)

Read in Linux v7.3.5 and master 741be8d29b7e; the OGC kernel's `amdgpu_atpx_handler.c`, `amdgpu_drv.c`,
`amdgpu_device.c`, `vga_switcheroo.c`, `pci.c` and `pci-driver.c` are the same files as upstream v7.3.5.

- amdgpu powers the card down 5 s after the last connector reads "disconnected" and nothing uses the card
  (`amdgpu_runtime_idle_check_display`). A monitor that keeps its connection while asleep never lets that happen;
  this monitor drops it.
- In ATPX mode the suspend goes through vga_switcheroo: amdgpu suspends the chip and puts it in D3, vga_switcheroo marks
  the card's bus as D3cold unconditionally, then calls the ATPX power switch. When that ACPI method aborts,
  `amdgpu_atpx_set_discrete_state` returns `-EIO` and `amdgpu_atpx_power_state` drops the error: the driver goes on as if
  the switch had worked. The root port `RP01` has ACPI power resources for D0 and D3hot, so the ports above the card can
  also go to D3cold, and the wake then waits for a link that does not come up.
- Why the graphics function does not answer was not shown (the ATPX code ran up to the missing object; what it did
  before that is not known).
- `amdgpu.runpm=1` or `2` (force BACO or BAMACO) does not keep the broken method from running: the card stays a
  PowerXpress client, and vga_switcheroo calls ATPX at every runtime suspend and resume. Two upstream reports say that
  the card then comes back, with the ACPI errors still logged (#6221 with `runpm=1`, ROCm #6101 with `runpm=2`, below);
  not tried here. Only forbidding runtime power management (`power/control` `on`, or `amdgpu.runpm=0`) keeps ATPX from
  being called at all.
- Why it began now (inference, not shown): upstream commit b456f591f925 (in 7.3.4) fixed a leaked runtime-PM reference
  that had kept many cards from ever powering down.

## Others with the same fault

- [drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591) (2025-09-21, ASUS ROG STRIX Z890-F,
  RX 9070 XT): the same two ACPI errors, then the card is lost.
- [drm/amd #6221](https://gitlab.freedesktop.org/drm/amd/-/work_items/6221) (2026-11-30, ASUS TUF Z890-PRO WIFI,
  RX 9070 XT): the BIOS's SSDT `AmdRef`/`AmdPeg` calls the same missing `PEG0.PEGP._OFF`/`_ON`. No kernel fix. This PC's BIOS
  has an SSDT with the same OEM id and table id ([acpi-tables.txt](acpi-tables.txt), from the kernel's table list; added
  on 2026-12-15, E-126).
- [ROCm/legacy-rocm-build #6101](https://github.com/ROCm/legacy-rocm-build/issues/6101#issuecomment-4293314872)
  (2026-04, a mini PC with a Radeon AI PRO R9700 in an external GPU dock): the same missing `PEG0.PEGP._ON`. An AMD
  engineer wrote "I think that's incorrect, it should be BACO"
  ([comment](https://github.com/ROCm/legacy-rocm-build/issues/6101#issuecomment-4293947036)), and later put it down to
  the dock not marking the card removable; with `amdgpu.runpm=2` the card powered down and came back
  ([comment](https://github.com/ROCm/legacy-rocm-build/issues/6101#issuecomment-4303034056)).
- [drm/amd #6221](https://gitlab.freedesktop.org/drm/amd/-/work_items/6221) also says that with `amdgpu.runpm=1`
  (forced BACO) the card came back, with the two ACPI errors at every power-down and wake.

## The earlier workaround, and the start since then (PHYSICAL)

On 2026-12-14 at 08:39:04 CST (the journal's `sudo` line), another assistant wrote `on` to `/sys/bus/pci/devices/0000:03:00.0/power/control` (runtime
power management forbidden until the next start) and added `amdgpu.runpm=0` to the next start's command line (staged,
not yet started). In the start since then the monitor dropped its connection three times and came back twice, after
7 h 26 min and after 57 min; no ATPX call, no failed link, no failed resume ([after-workaround.txt](after-workaround.txt)).
TGOS's K-6 has no finding for `amdgpu.runpm=0` (UNIT: `k6_findings` on this PC's command line with it).

## The fix in the image (D-055)

`image/files/usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules` runs `image/files/usr/libexec/tgos/tgos-gpu-runtime-pm` for
every PCI display device that amdgpu has taken (`add` and `bind`). The program answers yes when the PC is not portable
(no system battery, and neither the DMI chassis type nor the ACPI profile says portable) and amdgpu chose ATPX for the
card (its line in the kernel log). Without that line it reads amdgpu's driver-wide line ("detected switching method
... ATPX handle", and whether that ATPX is a hybrid one); without either, it answers yes when the PC has exactly two
devices of the classes that amdgpu counts (0x030000, 0x038000), the card is not removable, and an ACPI table holds
`ATPX` or the tables cannot be read. The rule then writes `on` to the card's `power/control`. Laptops, cards powered
down by BACO, BAMACO or BOCO, ways forced with `amdgpu.runpm=1` or `2`, external cards, and PCs with one display device
are left alone. A card that has already powered down when the rule runs gets a warning and no write, because the write
would only run the failing wake inside udev.

An independent review (four reviewers, each finding checked by a second one) found no fault that stops the fix. Its
confirmed findings were fixed before the pull request: forced ways and external cards, the display classes, a system
battery, a card already powered down, the reader's "could not be read" case, tests that skipped as root, and wording
and numbers in these records.

What was shown, and how well:

| What | Level | Record |
|---|---|---|
| Forbidding runtime power management prevents the fault on this PC | PHYSICAL (one start, three disconnects, two returns) | [after-workaround.txt](after-workaround.txt) |
| udev 262 parses the rule and runs it for `add` and `bind` of the card, not for `change`, the Intel graphics, the card's audio function or its switch | PHYSICAL in test mode (no program run, nothing written) | [on-the-pc.txt](on-the-pc.txt) |
| At the first start of 0.1.8, the rule kept the card powered before it powered down; `amdgpu.runpm=0` was gone | PHYSICAL (one start) | [first-start-0.1.8.txt](first-start-0.1.8.txt) |
| The program says yes on this PC: with the kernel's word (this start's log, read with `journalctl -k`), and without it (run as the user, who cannot open `/dev/kmsg`) | PHYSICAL for the decision; reading the real `/dev/kmsg` and the write by udev [UNTESTED] | [on-the-pc.txt](on-the-pc.txt) |
| udev's programs may read `/dev/kmsg` (`system syslog_read`, `CAP_SYSLOG`), the ACPI tables and DMI, and write one line to `/dev/kmsg` under SELinux | THEORETICAL (the PC's policy read with sesearch) | [selinux-policy.txt](selinux-policy.txt) |
| The decision for laptops, other ways of powering down, other drivers, one or three display devices, other cards' lines and forged lines, unreadable tables and logs, a card already powered down, the `/dev/kmsg` reader with fakes | UNIT: 58 tests, as the user and as root (in a container); 29 of 29 planted faults caught both ways | [unit-tests.txt](unit-tests.txt) |

**At the first start of 0.1.8 on this PC (2026-12-16, E-129, PHYSICAL,** [first-start-0.1.8.txt](first-start-0.1.8.txt)**):** the
workaround's `amdgpu.runpm=0` was no longer on the kernel command line; amdgpu chose ATPX again; the program logged "runtime
power management switched off for this boot" 8.90 s after the kernel started, 2.17 s after amdgpu's line at 6.74 s
(monotonic time, well inside the 5 s before a first power-down); the card's `power/control` read `on`, `runtime_status`
`active`, and `runtime_suspended_time` 0. So the rule wrote `on` at a real start before the card
powered down. That the screen then comes back after the monitor sleeps was not yet seen at that time.

Not shown: the screen coming back after a monitor sleep with the rule alone; a laptop or a second desktop. A start without a connected monitor leaves 5 s between amdgpu's start in the initramfs and its first
power-down. The rule can run only once the real root's udev runs: on this PC amdgpu had started at 6.80 s, and udev was
up at 7.96 s, after the switch to the real root and `tgos-protected-hardening`'s `daemon-reexec`; that leaves about
3.8 s. A card that powers down before the rule runs is lost until a restart; the program then says so as a warning.
Anything that writes `auto` to the card's `power/control` later (for example `powertop --auto-tune`) brings the fault
back.
