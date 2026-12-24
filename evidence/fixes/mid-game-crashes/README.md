# A crash of the whole system while the PC is used (E-520, E-521)

For the version after 0.1.10. Decisions: [D-250](../../../docs/decisions.md#d-250) and [D-251](../../../docs/decisions.md#d-251).
Everything here is **VIRTUAL** or **UNIT**. No PC was crashed, and what real firmware does is not known ([KI-301](../../../docs/known-issues.md)).

## What was there before

Read in the base image (Bazzite 45.20261207, kernel 7.3.6) and run in QEMU with that kernel:

- After a healthy start `kernel.panic` is 0: a panic leaves the PC on the crash screen until somebody holds the power button.
- The kernel can keep the end of its log in the firmware (`efi_pstore`). It is built in and switched off (`CONFIG_EFI_VARS_PSTORE_DEFAULT_DISABLE=y`). Writing `N` to
  `/sys/module/efi_pstore/parameters/pstore_disable` switches it on in a running system.
- systemd-pstore is enabled in the base. It copies a dump and deletes it without waiting until the copy is on the disk.
- efivarfs shows a dump to every user of the PC (mode 0644).

## Small systems (E-520)

[lab/cloud/crash-lab.sh](../../../lab/cloud/crash-lab.sh): the kernel of the base, 7.3.9, its systemd and the firmware interface in QEMU without KVM, with TGOS's own programs and units, a
stand-in for greenboot's target, a btrfs disk, and no SELinux. The crash is the kernel's own SysRq function. The logs hold what each start said, and end with the checks. They were made one
after the other: `loop`, `full` and `soft` with commit `6173dabd`, the next three with `ef449952`, `off` later. What changed in between is not used in those three.

| Case | Seen | Log |
|---|---|---|
| `loop`: three crashes in a row, each a few seconds after the health check | Each restarted the PC after 10 s, and each next start had one more report. In the fourth start nothing was armed (`kernel.panic` 0, store off). After an ordinary restart it was armed again. | [loop.log](small-systems/loop.log) |
| `shutdown`: a crash while an ordinary service stops at the shutdown | `kernel.panic` was 0 again, so the PC did not restart. The next start's report says "This PC crashed while it was shutting down", without a notice, and the start does not count towards the three. | [shutdown.log](small-systems/shutdown.log) |
| `full`: a crash, then a disk with 8 KB free | The next start noted which start the dump is about, had no room for the report, kept the dump in the firmware and armed nothing. The start after there was room had the report, with the version that crashed. | [full.log](small-systems/full.log) |
| `busy`: no crash; the PC is switched off while about 200 MB still wait for a disk that writes 5 MB/s | The note about the shutdown was there at once, before the disk had it. The next start has no report. | [busy.log](small-systems/busy.log) |
| `hang`: no crash; the program never comes to its answer | Its time limit ended it, nothing was armed in that start, and the shutdown was noted all the same. The next start has no report. | [hang.log](small-systems/hang.log) |
| `soft`: a crash; in the next start an error that the kernel survives, then `systemctl soft-reboot` | The run after it, under the same kernel, made the report of the error, with its version, and armed nothing. After an ordinary restart it was armed again. | [soft.log](small-systems/soft.log) |
| `off` (2026-12-24, [D-389](../../../docs/decisions.md#d-389)): no crash; the PC resets by itself, as after a hardware error | The program read the journal from inside its own unit, without a capability and behind its filter for system calls. The report has the time of the journal's last line, the hardware as the reason, and the mark for a notice. 8 of 8 checks. **Not shown: the kernel's own line about the reset.** In a virtual machine the kernel writes none, so the test put the words on the kernel's command line, and the lab's copy of the program looked for them there. | [off.log](small-systems/off.log) |

What these systems showed before they passed:

- A run of `loop` beside three others and the unit tests: the program did not end within its 20 s in one start, which said "no: the crash of an earlier start could not be read" and armed
  nothing, as D-250 wants it. So they run one at a time.
- `busy` failed twice. The note about the shutdown was a new version of `session.json` at first. Behind 290 MB it missed the unit's time limit, because the program waited for the disk without a
  limit. With a limit of 5 s it still missed it behind 200 MB at 5 MB/s: the kernel's list of waiting tasks shows the renaming of the file in `btrfs_log_new_name`, behind the log of the same
  file. An orderly shutdown then counted as a crash. Now the note is an empty file with the start's name, and nothing is renamed.
- `soft` failed: efivarfs does not list what the kernel wrote after the start, so the report of the error came only at the next real start, without a version and beside a second report of a
  sudden end.

## Whole systems (E-521)

Nine cases of [lab/edge-cases.py](../../../lab/edge-cases.py) on GitHub's machines with KVM: the developer build of `dev` with this branch's files over it, installed on an
empty disk, with a firmware with Secure Boot, a virtual TPM, and Plasma as the desktop. Unless the table says otherwise the crash is the kernel's own SysRq function, and the last start
of each case was looked at as a whole: which services ran, what SELinux refused, greenboot's check, the boot menu and `tgos status`.

| Case | Seen | Record |
|---|---|---|
| `a-crash-is-kept-and-told` | Three crashes: two in Protected Gaming Mode, which this PC starts in after its installation, the first of them with nobody logged in, and one in general mode. Each time the PC restarted after 10 s and had one more report, readable as D-251 says. One notice after the login, not again at the next login; a click opened the dashboard on the page Problems, and it stayed open. | [record](whole-pc/a-crash-is-kept-and-told.txt) |
| `crashes-in-a-row` | Three crashes restarted the PC. The fourth left it on the crash screen for the whole minute that the test waited; the report of that start says that the PC stopped without being shut down. After an ordinary restart everything was armed again. The version stayed the same. The notice's program, asked in both starts, says that the next crash stops the PC, and does not say it after the ordinary restart. | [record](whole-pc/crashes-in-a-row.txt) |
| `a-crash-before-the-health-check` | The PC restarted after 30 s, as before (D-130). Nothing was written into the firmware. | [record](whole-pc/a-crash-before-the-health-check.txt) |
| `a-crash-while-it-shuts-down` | The crash screen stayed; the PC did not start again by itself. The next start has the report "This PC crashed while it was shutting down", without a notice. | [record](whole-pc/a-crash-while-it-shuts-down.txt) |
| `a-crash-on-a-full-disk` | No report could be saved, the dump waited in the firmware, readable for root only, and nothing was armed. With room on the disk the next start made the report. | [record](whole-pc/a-crash-on-a-full-disk.txt) |
| `a-firmware-without-room` | With less than 16 KB free, and with the firmware's services switched off, nothing was armed. | [record](whole-pc/a-firmware-without-room.txt) |
| `the-report-of-a-crash-hangs` | The program was ended after 20 s, the desktop came, nothing was armed. The report came at the next start. | [record](whole-pc/the-report-of-a-crash-hangs.txt) |
| `an-error-that-the-kernel-survives` | An error made with the kernel's own test module: the PC ran on; a report without a notice after an ordinary restart, with one after a reset. After a sleep a crash was kept as well. | [record](whole-pc/an-error-that-the-kernel-survives.txt) |
| `a-crash-with-an-update` | A crash with a loaded update that waits for a restart: the old version started and the update had to be loaded again. A crash five seconds after the update's first health check: the update stayed. | [record](whole-pc/a-crash-with-an-update.txt) |

Pictures of the last run: [the notice after the first crash](pictures/crash-nobody-was-there.png), [the page Problems after a click on it](pictures/crash-the-page-problems.png) and
[the notice after the third crash](pictures/crash-in-general-mode.png). The second notice in them, about Fcitx5, is Bazzite's. The words of the notice and the report have changed since (E-760, [D-385](../../../docs/decisions.md#d-385)); the pictures show the old ones.

The runs, all VIRTUAL:

| Run | Code | Result |
|---|---|---|
| [51191277146](https://github.com/mattgrass2001-bit/tgos/actions/runs/51191277146) | `d750aff2` | 6 of 9 cases passed, 3 failed (below) |
| [51200408906](https://github.com/mattgrass2001-bit/tgos/actions/runs/51200408906) | `fef209d1` | 9 of 9 passed |
| [51222696735](https://github.com/mattgrass2001-bit/tgos/actions/runs/51222696735) | `ef449952` | 9 of 9 passed; the records above, but for `crashes-in-a-row` |
| [51228415454](https://github.com/mattgrass2001-bit/tgos/actions/runs/51228415454) | `05392e92` | `crashes-in-a-row` alone, because the notice after three crashes had changed: passed, 24 checks |

What the first run showed:

- [`a-crash-while-it-shuts-down`](whole-pc-first-run/a-crash-while-it-shuts-down.txt): a fault of TGOS. The report called it an ordinary crash and gave a notice. The shutdown was noted only when the service stopped,
  after most others. A small unit of its own, `tgos-crash-shutdown.service`, notes it first since then.
- [`a-firmware-without-room`](whole-pc-first-run/a-firmware-without-room.txt): a fault of the test. What it had put into the firmware did not keep it full: 34 KB were free after the next start.
- [`an-error-that-the-kernel-survives`](whole-pc-first-run/an-error-that-the-kernel-survives.txt): a fault of the test. The kernel ends the program that caused the error, here `insmod`, and the test took that for a failure.

## What this does not show

- Any real firmware, graphics driver or game. Every crash was made on purpose, most of them with SysRq, so the reports name that as the cause.
- A freeze, a hang of the graphics card and a power cut. They leave no dump ([KI-300](../../../docs/known-issues.md)). What TGOS does about a hang of the card came later: [E-580](../graphics-hangs/README.md). Since E-760 the report of such an end has the time at which the PC ran last, what to do, and on a Ryzen the reason that the processor noted ([D-389](../../../docs/decisions.md#d-389)); no real PC has shown that **[UNTESTED]**.
