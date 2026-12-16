# E-252: Fedora 45's GRUB in a lab VM under Secure Boot: gfxterm, normal_exit, and a start without the initrd (KI-149, D-124, D-125, VIRTUAL)

The lab case of the fourth audit's record ([Not shown](../README.md#not-shown)): what the GRUB that 0.1.8 installs does at its own
command line and editor. Level: **VIRTUAL**, one run, 2026-12-16 18:59 to 19:05 UTC, in the lab VM `tgos-dev` reverted to its
snapshot `m6-protected-0.1.8`: Secure Boot on (`mokutil`: "SecureBoot enabled"), a software TPM, the ESP's `shimx64.efi` and
`grubx64.efi` from `shim-x64-16.1-7` and `grub2-efi-x64-2.12-83.fc45` ([0-vm.txt](0-vm.txt)). [e252.sh](e252.sh),
[e252.log](e252.log). The keys went in through QEMU's keyboard (`lab/vm-display.py`), as a person at the PC would type them; a
picture was taken after each step, and GRUB's text also reached the serial console (1-, 2-, 3-console.txt). The script was reviewed
before its first run ([review-script.md](review-script.md)); the review's 5 points (a byte offset instead of a line count to mark the console, a check that the editor
opened and that GRUB ran the edited entry, the other GRUB files in 0-vm.txt, a fresh evidence folder) were changed before it ran.

The VM's own configuration: `/boot/grub2/grub.cfg` has `set timeout_style=menu`, `set timeout=1`; TGOS's `custom.cfg` raises it to 5 s
and sets `fallback=tgos-enroll-key` when no fallback is set; there is no `user.cfg` or `console.cfg`; nothing selects a terminal or a
theme. GRUB's menu showed at the restart, and one arrow key stopped its countdown.

## 1. `gfxterm`: built in, and it works

At the menu, `c` gave the command line ([1b](1b-command-line.png)).

- `terminal_output`: "Active output terminals: console. Available output terminals: serial_efi0 serial_com0 gfxterm"
  ([1c](1c-terminal_output.png)); `terminal_input`: active `console`, available `at_keyboard serial_efi0 serial_com0`
  ([1d](1d-terminal_input.png)).
- `insmod gfxterm`: no message ([1e](1e-insmod-gfxterm.png)). That says little by itself: no control showed what this GRUB prints when
  it refuses a module, and the list of available terminals can include names it would load from disk.
- **`terminal_output gfxterm` switched the screen to the graphical terminal** (under Secure Boot, where a module cannot come from
  disk, so `gfxterm` is built into the signed image) ([1f](1f-terminal_output-gfxterm.png)); `terminal_output`
  then said "Active output terminals: gfxterm" ([1g](1g-terminal_output-after.png)); its text no longer reached the serial console.
  `terminal_output console` switched back ([1h](1h-back-to-console.png)).

## 2. `normal_exit`: rescue mode is open

`normal_exit` at that command line ([2-console.txt](2-console.txt), in this order): GRUB drew its menu again; then printed "error:
../../grub-core/commands/boot.c:grub_loader_boot:196:you need to load the kernel first." (some GRUB code tried to boot when normal mode
ended; which code was not identified); then the command line's banner; then **"Entering rescue mode...", and the `grub rescue>`
prompt** ([2a](2a-normal_exit.png), which shows only the last two, the screen having been cleared).
There, `ls` listed `(memdisk) (proc) (hd0) (hd0,gpt4) (hd0,gpt3) (hd0,gpt2) (hd0,gpt1)` ([2b](2b-ls.png)), and `set` listed GRUB's
variables, among them `lockdown='y'`, `shim_lock='y'`, `check_signatures='no'` and `prefix='(hd0,gpt3)/grub2'` ([2c](2c-set.png)).
`insmod normal` and `normal` brought the menu back ([2d](2d-insmod-normal.png)).

## 3. The default protected entry without its `initrd` line: the kernel stops

After a reset (QMP `system_reset`), at the menu: `e` on `TGOS (Bazzite-based) (ostree:0)`, the protected entry of 0.1.8; the editor
showed `load_video`, `set gfxpayload=keep`, `insmod gzio`, the `linux` line with `tgos.mode=protected`, and the `initrd` line
([3b](3b-editor.png), [3c](3c-cursor.png): the cursor on the `initrd` line). Ctrl-A and Ctrl-K emptied that line
([3d](3d-initrd-line-emptied.png)), Ctrl-X ran the entry ("Booting a command list"). **The kernel stopped 0.5 s in:**

> VFS: Cannot open root device "UUID=ce9e9258-69a0-430f-9264-a3178ab59e4c" or unknown-block(0,0): error -19
> Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)

The screen showed the kernel's panic page ([3e](3e-after-90-s.png), 90 s later) and no system came up (no ssh within 90 s)
([3-console.txt](3-console.txt)). Nothing of user space ran, so no attestation could.

## What this shows and what it does not

- **The entrances to B4-1 and RA4-1 exist on this GRUB (VIRTUAL):** Fedora 45's signed GRUB has `gfxterm` built in and switches to it
  on a command, and `normal_exit` opens rescue mode, under Secure Boot with lockdown. A configuration or a person can reach both. So
  K-10's refusal of the two words in PCR 8 (D-124) is needed; the reads themselves were not run (below); whether either word, typed at the command line or in rescue mode, appears in
  PCR 8 was not looked at here (the run started no system afterwards).
- **D-125's premise holds for this kernel (VIRTUAL):** started by GRUB without its initrd, with `root=UUID=...`, it cannot mount its
  root and panics before user space.
- Not shown: whether `gfxmenu` is built in and its theme read (B4-1's actual read), `load_env -f` of the published initrd in rescue
  mode (RA4-1's read), what PCR 8 and PCR 9 hold after either, what the automatic boot attempt at the end of normal mode does when a
  `linux` command has already loaded a kernel (RA4-1's form B) **[UNTESTED]**, and a real PC's GRUB.

An independent review of these records found 10 points, all confirmed and changed ([review.md](review.md)).
