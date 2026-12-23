# KI-60: how systemd, kmod and dracut of the 0.1.8 image read the command line, seen in boots (E-143, VIRTUAL, 2026-12-15)

The six lines that [cmdline.md](../cmdline.md) says need a lab VM booted with them ("These need a lab VM booted with the line"), booted
in the container lab on the development PC, one boot per line; lines 2 and 3 once more (a trial of the driver, and line 3 with vfio
unloaded first), and CMD-1's own measured line as case 1b after an independent review (below). Nothing ran on the development PC.

**The system.** VM `tgos-dev`, reverted before every case to its snapshot `m6-protected-0.1.8`. For cases 1 to 6 (09:14 to 09:47 UTC)
that was TGOS 0.1.8 of candidate 2 (`ae04419`, image `45.20261207-tgos.0.1.8`, kernel 7.3.6-ogc4.1, systemd 262.2, dracut 111, kmod of the base),
taken by candidate 2's release test at 08:37 UTC after the signed update from 0.1.7 (its log is on the branch `wip/release-0.1.8-candidate-2`,
`evidence/M5/0.1.8/release-run.log`); for case 1b (13:25 UTC) the snapshot of candidate 4's release test (10:10 UTC, [log](../../../M5/0.1.8/release-run.log)).
OVMF with Secure Boot, a software TPM, an emulated IOMMU. The readers are the
Bazzite base's (`ghcr.io/ublue-os/bazzite@sha256:c26449834016...`), the same in candidates 2, 3 and 4. `tgos status` is the
image's; `src/tgos/policy/` is the same in candidates 2, 3 and 4 (`git diff ae04419 ec446e5 -- src/tgos/policy` is empty).

**How the words got onto the line, as a person would.** In the running system ([ki60-guest.sh](ki60-guest.sh)): a one-shot GRUB
entry `ki60-N` in `/boot/loader/entries/`, a copy of the default deployment's BLS entry whose `options` are the General-mode line
that TGOS writes for that deployment (`tgos-general-0` in `/boot/grub2/custom.cfg`) followed by the words exactly as written in the
list, then `grub2-reboot ki60-N` and a restart. GRUB's `blscfg` puts the options into a `linux` command, which GRUB's own script
parser reads, so this is what typing the same text after `e` in GRUB's menu gives. The driver: [ki60.sh](ki60.sh),
[ki60-all.sh](ki60-all.sh); a shell that stopped the boot was read on the serial console ([serial-cmd.py](serial-cmd.py)).

**GRUB changes quotes.** GRUB's script parser reads `'`, `"` and `\` itself, and GRUB hands each argument to the kernel with `\` before
every `'`, `"` and `\` (`grub_create_loader_cmdline`). So `p='"' systemd.debug_shell=1 '"'` typed into GRUB arrived as `p=\" systemd.debug_shell=1 \"`
(case 1), and `p=\'\"\' systemd.debug_shell=1 \'\"\'` typed into GRUB arrived as CMD-1's measured line `p=\'\"\' systemd.debug_shell=1 \'\"\'` (case 1b).
A quote reaches the kernel's line only with a `\` before it. Where both could be read (cases 1, 1b, 2, 3 and 6), `/proc/cmdline` and the
`kernel_cmdline:` event GRUB measured into PCR 8 carry the same words; `/proc/cmdline` begins with `BOOT_IMAGE=` where the event begins
with the path, the event ends with `\0`, and the event log tool escapes `\` and `"` once more (each record shows both).

| Case | Typed into GRUB (after the General line) | `/proc/cmdline` ends with | What the system did | `tgos status` (K-6) | The reading in [cmdline.md](../cmdline.md) |
|---|---|---|---|---|---|
| 1 ([record](case1.txt), [tty9](case1-tty9.png)) | `p='"' systemd.debug_shell=1 '"'` | `p=\" systemd.debug_shell=1 \"` | `debug-shell.service` inactive, nothing on tty9 | `not_met`; K-6 fails and names `systemd.debug_shell=1` ("in an older systemd's reading") | Not CMD-1's line: GRUB's parser took the single quotes, so this is finding 4's shape (as case 6). systemd 262 reads it as one parameter |
| 1b ([record](case1b.txt), [tty9](case1b-tty9.png), [typed](case1b-words.txt)) | `p=\'\"\' systemd.debug_shell=1 \'\"\'` | `p=\'\"\' systemd.debug_shell=1 \'\"\'` (CMD-1's measured line) | **`debug-shell.service` active ("enabled-runtime"), `/bin/sh` on tty9: a root shell `sh-5.3#` without a login** | `not_met`; K-6 fails and names `systemd.debug_shell=1` ("in systemd's reading of /proc/cmdline, where ' and \" quote and a backslash is kept") | CMD-1: **confirmed** for systemd 262 through TGOS's GRUB, as a person can type it after `e` |
| 2 ([record](case2.txt), [trial](case2-trial.txt)) | `-- vfio.enable_unsafe_noiommu_mode=1` | the same | `/sys/module/vfio/parameters/enable_unsafe_noiommu_mode` reads `Y` | `not_met`; K-6 names it ("modprobe's reading, which does not stop at '--'") | CMD-2: **confirmed**. kmod applies a module option after `--` (here when the initramfs loads vfio, below) |
| 3 ([record](case3.txt), [again](case3-again-vfio-unloaded-first.txt)) | `char-major-10-196.enable_unsafe_noiommu_mode=1` | the same | the image loads vfio in the initramfs by its own name (dracut logs "Using kernel command line parameters: rd.driver.pre=vfio rd.driver.pre=vfio_iommu_type1 rd.driver.pre=vfio_pci", from the initramfs's own files, not the line): `N`. After `modprobe -r` of the four vfio modules, `modprobe -v char-major-10-196` ran `insmod .../vfio.ko enable_unsafe_noiommu_mode=1`: `Y`. `modprobe vfio` by its own name afterwards: `N` | `not_met`; K-6 names it | Finding 3: **confirmed**. kmod gives a module the options of the alias it was asked for. On this image it needs a load by the alias (root, after unloading vfio) |
| 4 ([record](case4.txt), [serial](case4-serial.txt), [K-6](k6-of-cases-4-and-5.txt)) | `-- init=/bin/sh` | (no shell: read from the serial log) | `initrd-switch-root.service` started `/bin/sh` as PID 1 of the real root (`PID: 1 Comm: sh` right after "Starting initrd-switch-root.service"); it took `rhgb`, a word of the line, as a script to run ("/bin/sh: rhgb: N..."), exited with 127 (`exitcode=0x00007f00`), and the kernel stopped ("Attempted to kill init") | no boot to run it in; candidate 3's K-6 on the same line: `init=/bin/sh (after '--'): replaces the init process` | Finding 2: **confirmed**. `systemctl switch-root` takes `init=` after `--` |
| 5 ([record](case5.txt), [K-6](k6-of-cases-4-and-5.txt)) | `-- -- rd.break` | `... tgos.mode=general -- -- rd.break` | `dracut-pre-pivot: Warning: Break before switch_root`, "Entering emergency mode", a root shell `switch_root:/var/roothome#` on the serial console, no login | no boot to run it in; candidate 3's K-6 on the same line names `rd.break` | Finding 1: **confirmed**. dracut reads on after a second `--` |
| 6 ([record](case6.txt), [tty9](case6-tty9.png)) | `x=\" systemd.debug_shell=1 y=\"` | `x=\" systemd.debug_shell=1 y=\"` | `debug-shell.service` inactive, nothing on tty9 | `not_met`; K-6 names `systemd.debug_shell=1` ("in an older systemd's reading") | Finding 4: **confirmed for systemd 262** (one parameter, no shell). The older systemd that would split it is not in the image and was not tried |

In cases 1, 1b, 2, 3 and 6 the verdict was `not_met` with K-3, K-4, IO-1 and K-6 failing: a General-mode line lacks the protected
parameters anyway. The point of these rows is that K-6 itself names the word.

**Found by the review.** An independent review of this record (2026-12-15) pointed out that case 1 had not booted CMD-1's line at all, and that it can be typed into GRUB; case 1b did so, and systemd 262 started the debug shell. It also asked for the serial lines behind case 4 ([case4-serial.txt](case4-serial.txt)).

**What this does not show.** A raw `'` or `"` without a `\` before it on the kernel's line: TGOS's GRUB cannot produce one. A systemd older than 262. Protected lines with the words (the General line was used, as the list asks for an unprotected
entry; K-6 judges the measured line the same way in either mode). Real hardware.
