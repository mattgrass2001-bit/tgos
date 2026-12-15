# Draft: a desktop Z890 BIOS offers ATPX, and the card never powers back on (KI-80)

**Status: draft, not filed.** For the owner to file, or not. See [README.md](README.md).

## Where it goes

1. **A comment on [drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591).** An AMD maintainer
   attached a patch there on 2025-09-22 that keeps amdgpu from using such ATPX methods, and the reporter said it worked.
   No such commit was found upstream on 2026-12-15. A third affected board, and a case where the card drives the
   monitor (so the fault costs the screen, not only a headless card), may help that patch along. The comment links
   [#6221](https://gitlab.freedesktop.org/drm/amd/-/work_items/6221), which has the same BIOS table.
2. **A report to the board maker** (Gigabyte's support form). The fault is in the BIOS: the table names an ACPI object
   that the board does not have. The same table on two ASUS Z890 boards suggests shared reference code; that is an
   inference, not shown.

TGOS already works around the fault in its image (D-055): a udev rule keeps runtime power management off for an AMD
card that amdgpu runs through ATPX on a PC that is not portable. The reports would let that rule be removed one day.

## A. Comment for drm/amd #4591

> A third Z890 board with the same BIOS table, and here the fault costs the display: **Gigabyte Z890 EAGLE WIFI7**,
> BIOS F21 (AMI, 2026-06-11), Intel Core Ultra 7 270K Plus with its integrated graphics enabled (no monitor on it),
> Radeon RX 9070 XT driving the only monitor over DisplayPort. Kernel 7.3.5 (Bazzite's 7.3.5-ogc3.1.fc45; the ATPX,
> vga_switcheroo and PCI files are the same as upstream v7.3.5).
>
> The board has the same SSDT as #6221:
>
> ```
> ACPI: SSDT 0x000000004186B000 000CBD (v01 AmdRef AmdPeg   00001000 INTL 20210930)
> ```
>
> and amdgpu takes ATPX at every start:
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
> When the monitor sleeps it drops its DisplayPort connection, and 5 s later the card runtime-suspends. In 2 of 10
> starts this happened, and both times the card never came back until a hard reset:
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
> With `power/control` set to `on` for the card (the same effect as `amdgpu.runpm=0`), a later start saw the monitor
> drop its connection three times and come back twice, after 7 h 26 min and after 57 min, with no ATPX call.
>
> Two questions:
>
> 1. Could the "filter ATPX methods" patch from this issue go upstream? I could not find it in mainline or in
>    `amd-staging-drm-next` (2026-12-15). I have not tested it.
> 2. Independently of the BIOS: `amdgpu_atpx_power_state()` ignores the `-EIO` that
>    `amdgpu_atpx_set_discrete_state()` returns when the ATPX call fails, so the suspend goes on as if the card had been
>    switched off (and vga_switcheroo has already marked the bus D3cold). Would it make sense to fail the runtime
>    suspend, or stop using ATPX power control after the first failure? Then a broken BIOS would cost idle power
>    instead of the display. (This is from reading the source, not tested.)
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
> The same table and the same error are reported on ASUS Z890 boards:
> https://gitlab.freedesktop.org/drm/amd/-/work_items/4591 and
> https://gitlab.freedesktop.org/drm/amd/-/work_items/6221.
> An AMD Linux driver developer described it there as a BIOS bug.
>
> Contact: <the owner's choice>.

## What the drafts claim, and how well

| Claim | Level | Where |
|---|---|---|
| The ATPX choice, the ACPI errors, the failed link and resumes, the two lost starts | PHYSICAL (the development PC's journal, 2026-12-10 to 2026-12-14) | [record](../../evidence/fixes/real-pc/display-wake/README.md), E-120 |
| The SSDT `AmdRef`/`AmdPeg` is on this board; no `PEG0` (the card's slot is `RP01`) | PHYSICAL (the kernel's table list and sysfs `firmware_node`; the table's contents not read, which needs root) | [acpi-tables.txt](../../evidence/fixes/real-pc/display-wake/acpi-tables.txt), [on-the-pc.txt](../../evidence/fixes/real-pc/display-wake/on-the-pc.txt), E-126 |
| `power/control` `on` prevents the fault | PHYSICAL (one start, three disconnects, two returns) | [after-workaround.txt](../../evidence/fixes/real-pc/display-wake/after-workaround.txt) |
| amdgpu ignores the ATPX call's failure | THEORETICAL (v7.3.5 and mainline `amdgpu_atpx_handler.c`, read on 2026-12-15) | E-120, E-126 |
| The power-control function is the one that calls `PEG0.PEGP` | From #6221's reading of the same table; on this PC only the method's name and the missing object are seen in the log | drm/amd #6221 |
| The same table on several boards comes from shared reference code | Inference, not shown | this draft |
