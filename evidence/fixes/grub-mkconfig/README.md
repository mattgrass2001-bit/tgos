# A boot menu written by grub2-mkconfig and check K-10 (KI-185, D-161, E-323)

**UNIT**, 2026-12-22, in a cloud container. The published developer image `dev-gcb3eb86` (Bazzite 45.20261207, desktop) was unpacked and entered with `chroot`.
No GRUB and no PC was started.

## What was seen

- The image has no `/etc/default/grub`. `ujust regenerate-grub` and `ujust grub-timeout` (`80-bazzite.just`, and buttons in `yafti.yml`, the Bazzite Portal) run
  `grub2-mkconfig`.
- [menus.sh](menus.sh) ran the image's own `grub2-mkconfig` twice. `grub2-probe`, which asks a real PC's disks, was a stand-in with made-up answers.
  - Without a file: [menu-without-the-file.cfg](menu-without-the-file.cfg) has `insmod gfxterm` and `terminal_output gfxterm`.
  - With TGOS's file: [menu-with-the-file.cfg](menu-with-the-file.cfg) has `terminal_output console` in their place. No other line differs.
- `tests/test_grub_default.py` puts the terminal commands of each menu into the event log of the genuine 0.1.8 start (VIRTUAL). K-10 fails with the first menu and
  passes with the second.
- The new lines of `image/build/build.sh` pass in the unpacked image with the file and stop with an empty one.

## What was not shown

- A start of a PC or a VM from either menu. GRUB's words in PCR 8 are taken from the menu's text, as GRUB measures each command after expanding it.
- That `ujust grub-timeout` works to its end with the file. Read in the recipe: it asks "Existing GRUB File ... Continue", adds its timeout, and puts the file back.
