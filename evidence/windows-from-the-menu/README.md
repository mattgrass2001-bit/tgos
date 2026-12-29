# Windows in GRUB's own menu, and the count of starts (E-857)

2026-12-24. The fault is [KI-492](../../docs/known-issues.md), the repair [D-431](../../docs/decisions.md#d-431).

## What happens without the repair

greenboot's part of GRUB takes one off `boot_counter` each time the menu comes up ([`sources/08_fallback_counting`](sources/08_fallback_counting)), and starts the second line when the count is used up. Which line is picked then makes no difference.
A start of Windows from GRUB's menu takes one off as well, and no greenboot runs in Windows to put it back. After the fourth start of Windows in a row the count is at 0. The next start of TGOS is the older version.

The menu of a TGOS installation has no line for Windows. `ujust regenerate-grub` and `ujust grub-timeout` write one, with the base's `grub2-mkconfig` ([`sources/30_os-prober`](sources/30_os-prober)).

## GRUB itself (VIRTUAL for GRUB, no TGOS runs here)

`grub_windows.py` lets the base's `grub2-mkconfig` write the menu, once as Bazzite has it and once with the step that TGOS's image build adds. Then the base's signed `grubx64.efi` starts with that menu in QEMU, the line for Windows is picked with the
keyboard, and GRUB's environment is read. "Windows" is a small program that prints its name. `grub2-probe` and `os-prober` are stand-ins, because there is no real disk to ask.

- [`grub-windows.txt`](grub-windows.txt): the output. As Bazzite writes the menu: from 4 to 3, 2, 1, 0, and then the second line starts by itself. With the step: 4 stays 4, however often Windows is started, and a version of TGOS that never finishes its start is still
  left after four starts.
- [`menu-as-bazzite-writes-it.cfg`](menu-as-bazzite-writes-it.cfg), [`menu-with-the-step.cfg`](menu-with-the-step.cfg): the lines for Windows in the two menus. The unit tests read them.

## In a whole virtual PC (VIRTUAL)

`lab/edge-cases.py windows-from-the-boot-menu`, on GitHub's machines: TGOS is installed, `ujust regenerate-grub` writes a menu with a line for Windows, and that line is picked four times in a row. Then an update is loaded, and the line is picked four times
once more. A program that shim accepts stands where Windows's boot loader is.

- **0.1.10 as published** ([output](lab-with-0.1.10.txt)): after the four starts the PC ran the older version, and the note for the login's notice named the newer one as a version that did not start. The daily update brought nothing then, because the version that ran
  now follows another address in the lab. 4 of 11 checks failed.
- **With the repair** ([output](lab-with-the-step.txt)): the same version ran after the four starts, and nobody was told anything. The update that was loaded before four starts of Windows started, and updates skip nothing. 11 of 11 checks passed.

## With stand-ins (UNIT)

`tests/test_windows_in_the_boot_menu.py`: the step in the build and the changes of the base that stop it; the question whether a menu has a line that is counted; what the notice says. 27 of its 40 tests fail with the files of before.

## What was not shown

- **A real Windows, and a real PC.** Fast startup of Windows, its own boot menu and BitLocker are not part of it. The step runs before Windows' boot loader is read.
- **A menu line of an old Linux.** `30_os-prober` writes those with the same function, so they get the step too (read, and the test counts the lines that call it). None was started.
- **A `/boot` that GRUB cannot write** (btrfs, RAID): there no count works at all, before and after. With the step GRUB shows an error there before Windows starts and waits about ten seconds, or for a key (the last case of [the output](grub-windows.txt): 14 seconds instead of 5).
