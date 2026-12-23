# Draft: a desktop Z890 BIOS offers ATPX, and the card never powers back on (KI-80)

**Status: draft, not filed.** Whether to file it is not decided. See [README.md](README.md).

## Where it goes

1. **A comment on [drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591).** An AMD maintainer
   attached a patch there on 2025-09-22 that keeps amdgpu from using such ATPX methods, and the reporter said it worked.
   No such commit was found upstream on 2026-12-15. A third affected board, and a case where the card drives the
   monitor (so the fault costs the screen, not only a headless card), may help that patch along. The comment links
   [#6221](https://gitlab.freedesktop.org/drm/amd/-/work_items/6221), whose board has a BIOS table with the same name.
2. **A report to the board maker** (Gigabyte's support form). The fault is in the BIOS: the table names an ACPI object
   that the board does not have. A table with the same header on two ASUS Z890 boards suggests shared reference code;
   that is an inference, not shown.

A fix for TGOS is in 0.1.8 (D-055; released on 2026-12-15, not yet run at a real start): a udev rule keeps runtime power
management off for an AMD card that amdgpu runs through ATPX on a PC that is not portable. Fixes upstream would let that
rule be removed one day.

## A. Comment for drm/amd #4591

> A third Z890 board with this BIOS table, and here the fault costs the display: **Gigabyte Z890 EAGLE WIFI7**,
> BIOS F21 (AMI, 2026-06-11), Intel Core Ultra 7 270K Plus with its integrated graphics enabled (no monitor on it),
> Radeon RX 9070 XT driving the only monitor over DisplayPort. Kernel 7.3.5 (Bazzite's 7.3.5-ogc3.1.fc45; the ATPX,
> vga_switcheroo and PCI files are the same as upstream v7.3.5).
>
> The board has an SSDT with the same header (ids, length, revision, compiler) as the one disassembled earlier in this
> issue (the pastebin in the comment of 2025-11-08), whose ATPX function 2 calls `PEG0.PEGP._OFF` and `_ON`, and the
> same ids as #6221:
>
> ```
> ACPI: SSDT 0x000000004186B000 000CBD (v01 AmdRef AmdPeg   00001000 INTL 20210930)
> ```
>
> (I could not dump the table itself on this machine; I only have the kernel's table list.) amdgpu takes ATPX at every
> start:
>
> ```
> amdgpu: vga_switcheroo: detected switching method \_SB_.PC00.GFX0.ATPX handle
> amdgpu: ATPX version 1, functions 0x000000bf
> amdgpu 0000:03:00.0: Using ATPX for runtime pm
> ```
>
> The card sits behind the root port `\_SB_.PC00.RP01` (00:06.0, with `_PR0`/`_PR3` power resources), its switch at
> `RP01.PXSX`. There is no `\_SB.PC00.PEG0` on this board.
>
> This monitor drops its DisplayPort connection when it sleeps. With no monitor connected and the card idle for 5 s,
> the card runtime-suspends. That happened in 2 of 10 starts, and both times the card never came back until a hard
> reset:
>
> ```
> ACPI BIOS Error (bug): Could not resolve symbol [\_SB.PC00.PEG0.PEGP._OFF], AE_NOT_FOUND
> ACPI Error: Aborting method \_SB.PC00.GFX0.ATPX due to previous error (AE_NOT_FOUND)
> ...
> pcieport 0000:02:00.0: broken device, retraining non-functional downstream link at 2.5GT/s
> pcieport 0000:02:00.0: retraining failed
> pcieport 0000:02:00.0: Data Link Layer Link Active not set in 100 msec
> ACPI BIOS Error (bug): Could not resolve symbol [\_SB.PC00.PEG0.PEGP._ON], AE_NOT_FOUND
> amdgpu 0000:03:00.0: resume of IP block <gfx_v12_0> failed -110
> ```
>
> One start logged 25 failed resumes in about an hour, the other 466 in 34 minutes, then no more tries; the PC ran on
> with no picture.
> With `power/control` set to `on` for the card (which should match `amdgpu.runpm=0`; not tried), a later start saw
> the monitor drop its connection three times and come back twice, after 7 h 26 min and after 57 min, with no ATPX
> error in the log.
>
> Two questions:
>
> 1. Could the "filter ATPX methods" patch from this issue go upstream? I could not find it in mainline or in
>    `amd-staging-drm-next` (2026-12-15). I have not tested it.
> 2. The failure is silent today: `amdgpu_atpx_power_state()` ignores the `-EIO` from
>    `amdgpu_atpx_set_discrete_state()`, and `vga_switcheroo_power_switch()` is `void` and runs after
>    `vga_switcheroo_runtime_suspend()` has suspended the device and marked the bus D3cold. Handling the error there
>    would come too late for this board anyway: each lost start had exactly one `PEGP._OFF` failure, the first. So the
>    useful check seems to be before the first power-down, for example at probe time, which is perhaps what the patch
>    here does. (From reading v7.3.5 and mainline, not tested.)
>
> Possibly relevant to why this appeared only recently on this PC (an inference, not shown): b456f591f925 in 7.3.4
> fixed a leaked runtime-PM reference that had kept many cards from ever suspending.
>
> Our notes and logs: https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/fixes/real-pc/display-wake/README.md

**Before filing:** check that #4591 has not been fixed or closed since 2026-12-15, and that the record links point at
a branch where the records are (`dev` until they reach `main`).

## B. Report to Gigabyte support (board maker)

Fill in the angle brackets only in the vendor's form, never in this repository.

> **Product:** Z890 EAGLE WIFI7, BIOS F21. Serial number: <from the board's label>.
> **Operating system:** Linux (kernel 7.3.5), also affects other Linux distributions.
>
> **Problem:** the BIOS contains an ACPI table (SSDT, OEM id `AmdRef`, table id `AmdPeg`) that gives the integrated
> graphics device a PowerXpress method, `\_SB.PC00.GFX0.ATPX`. Its power-control function calls
> `\_SB.PC00.PEG0.PEGP._OFF` and `_ON`, but this board has no `\_SB.PC00.PEG0`: the graphics card's slot is
> `\_SB.PC00.RP01`. The Linux AMD graphics driver uses this method to power the graphics card down when no monitor is
> active. The method fails with "Could not resolve symbol [\_SB.PC00.PEG0.PEGP._OFF], AE_NOT_FOUND", the card does not
> power back on, and the screen stays dark until the PC is reset.
>
> **Request:** remove the PowerXpress (ATPX) method from this desktop board's BIOS, or make it refer to the slot that
> exists (`RP01`). PowerXpress is meant for laptops with switchable graphics.
>
> A table with the same header and the same error are reported on ASUS Z890 boards:
> https://gitlab.freedesktop.org/drm/amd/-/work_items/4591 and
> https://gitlab.freedesktop.org/drm/amd/-/work_items/6221.
> An AMD Linux driver developer described it there as a BIOS bug.
>
> Contact: <the sender's choice>.

## What the drafts claim, and how well

| Claim | Level | Where |
|---|---|---|
| The ATPX choice, the ACPI errors, the failed link and resumes, the two lost starts | PHYSICAL (the development PC's journal, 2026-12-10 to 2026-12-14) | [record](../../evidence/fixes/real-pc/display-wake/README.md), E-120 |
| The SSDT `AmdRef`/`AmdPeg` is on this board; no `PEG0` (the card's slot is `RP01`) | PHYSICAL (the kernel's table list and sysfs `firmware_node`; the table's contents not read, which needs root) | [acpi-tables.txt](../../evidence/fixes/real-pc/display-wake/acpi-tables.txt), [on-the-pc.txt](../../evidence/fixes/real-pc/display-wake/on-the-pc.txt), E-126 |
| `power/control` `on` prevents the fault | PHYSICAL (one start, three disconnects, two returns); `amdgpu.runpm=0` [UNTESTED] | [after-workaround.txt](../../evidence/fixes/real-pc/display-wake/after-workaround.txt) |
| amdgpu ignores the ATPX call's failure, and vga_switcheroo could not pass it on | THEORETICAL (v7.3.5 and mainline `amdgpu_atpx_handler.c` and `vga_switcheroo.c`, read on 2026-12-15) | E-120, E-126 |
| ATPX function 2 (power control) is the one that calls `PEG0.PEGP` | From the disassembly of a table with the same header on #4591's board (pastebin linked there on 2025-11-08) and #6221's description; on this PC only the method's name and the missing object are seen in the log | drm/amd #4591, #6221 |
| The same table on several boards comes from shared reference code | Inference, not shown | this draft |
