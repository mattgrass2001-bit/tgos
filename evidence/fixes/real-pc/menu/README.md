# The way back to the key screen (TGOS 0.1.8)

Section **menu** of the 0.1.8 brief, 2026-12-11. All VIRTUAL: QEMU/KVM, OVMF with Secure Boot and Microsoft's keys, a software TPM. Nothing here ran on a real PC.

On the first real PC TGOS did not start after the installation. The blue screen had asked for a password that nobody there knew, and the request was gone, so the PC did not trust the key of the TGOS
kernel: GRUB said `bad shim signature`, and nothing in the boot menu led back to the blue screen (E-063). Now:

- The boot menu has a last entry, **"TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel"**. GRUB opens it by itself when the automatic start fails. It says what to do, and Esc
  opens the blue screen (shim's MokManager).
- The key is a file on the EFI partition, `TGOS-KERNEL-KEY.cer`. `tgos bootentries regenerate` keeps it equal to the certificate in the image, at every start and every shutdown. "Enroll key from disk"
  asks for no password.

## The whole system

A VM from the 0.1.7 LAB image, then updated with `bootc` to the same image with this section's three files.

| Step | Seen | Record |
|---|---|---|
| 0.1.7, Secure Boot on, key not enrolled | the error, "Failed to boot both default and fallback entries.", then the menu again, without a way out | [error](pictures/0.1.7-error.png), [menu](pictures/0.1.7-menu-again.png) |
| The update (with Secure Boot off, because 0.1.7 does not start otherwise) | the shutdown is still 0.1.7's; the first start of the new code writes the entry and the key file | [log](update-and-key-file.txt) |
| Secure Boot off | the entry is not in the menu; TGOS starts | [picture](pictures/secure-boot-off.png) |
| Secure Boot on, key not enrolled, nobody touches a key | the entry opens by itself | [menu](pictures/boot-menu.png), [text](pictures/1-the-entry-opens-by-itself.png) |
| Esc, then the key from disk, with the keyboard | the eight screens below; the PC restarts and TGOS starts | pictures below |
| The running system | `mokutil` lists the key; `tgos status`: MET_ON_VIRTUAL_TPM; remote attestation: `met_on_virtual_tpm` | [status](after-enrolment.txt), [attestation](attestation.txt) |
| The entry chosen by hand although the key is there, then "Continue boot" | the PC restarts, TGOS starts, its measurements are those of any other start | [picture](pictures/by-hand.png), [attestation](attestation.txt) |
| General mode once, and back | as before | [log](after-enrolment.txt) |

## What the screens say, word for word (shim 16.1)

| | Screen | Marked at first | To do |
|---|---|---|---|
| [1](pictures/1-the-entry-opens-by-itself.png) | GRUB's two errors, then the text of the entry | | Esc |
| [2](pictures/2-press-any-key.png) | "Shim UEFI key management", "Press any key to perform MOK management", "Booting in 10 seconds" (counts down) | | any key |
| [3](pictures/3-enroll-key-from-disk.png) | "Perform MOK management": Continue boot, Enroll key from disk, Enroll hash from disk | Continue boot | Down, Enter |
| [4](pictures/4-disk.png) | "Select Key", "The selected key will be enrolled into the MOK database", "This means any binaries signed with it will be run without prompting", "Remember to make sure it is a genuine key before Enrolling it", and the disks. Here `EFI-SYSTEM`; an EFI partition without a name shows as `PciRoot(0)/Pci(...)/HD(2,GPT,...)` | the first disk | Enter |
| [5](pictures/5-key-file.png) | the same heading: EFI/, TGOS-KERNEL-KEY.cer | EFI/ | Down, Enter |
| [6](pictures/6-continue.png) | "[Enroll MOK]": View key 0, Continue | View key 0 | Down, Enter |
| [7](pictures/7-yes.png) | "Enroll the key(s)?": No, Yes | No | Down, Enter |
| [8](pictures/8-reboot.png) | "Perform MOK management": Reboot, Enroll key from disk, Enroll hash from disk | Reboot | Enter |

*Added on 2026-12-15:* since the prover's F1 the text asks for "View key 0" on screen 6 first: it should show `[Subject]`
`CN=ublue kernel, O=Universal Blue` and `[Fingerprint]` `2b e9 91 e3 b1 b5 40 70 f4 3d` / `80 bb 13 eb c6 57 e5 a3 78 0d` (read in
shim's source, not seen: [FIXES.md](FIXES.md)).

Nothing has to be typed, so the keyboard layout does not matter. The order of the files and disks can be another one: choose them by name. The name of a disk in this list is the name of its EFI file
system: Windows' own on the first real PC is called `SYSTEM` (read there with `lsblk`, PHYSICAL); one that `mkfs.vfat` makes without `-n` has none. Esc in the lists leads back to screen 3. Esc on screen 3,
"Continue boot" or no key within ten seconds restarts the PC, and the entry opens again.

## Single cases

A small VM, for each case with a new disk and new firmware variables: the image's own signed shim, MokManager, GRUB and kernel, GRUB's configuration from the image, and the block that the new code
writes. All 19 ran twice, with the files of 0.1.7 and with those of the 0.1.8 image that was in the lab at that time (kernel 7.3.6), with the same result
([texts of all screens](cases.txt), judged by [judge.py](tools/judge.py); made by [cases.sh](tools/cases.sh)).

| Case | What happens |
|---|---|
| `old`: the block of 0.1.7 | the dead end |
| `missed-request`: as in E-063, a request to enroll the key is waiting; here nobody answers the blue screen | the entry opens by itself, the key is enrolled from disk, the TGOS kernel starts. After a blue screen GRUB has only 80x25 characters in the same start: everything fits ([picture](pictures/after-a-missed-blue-screen.png)) |
| `by-hand`: a key was pressed in the menu, so GRUB's automatic start is off | the error, then the menu; the entry chosen there leads to the same end |
| `boot-password`: a GRUB password is set | the entry asks for user name and password. Wrong: back to the menu. Right: the text ([picture](pictures/grub-password.png)) |
| `not-secure`: Secure Boot off | no entry, the kernel starts |
| `no-key-file`, `no-mokmanager` | no entry, no fallback: the dead end, as in 0.1.7 |
| `time-over`: nobody is there for an hour (for the test: six seconds) | the menu, without a countdown |
| `missed-countdown`: the ten seconds of the blue screen pass | the PC restarts, the entry opens again |
| `esc-three-times`: somebody presses Esc more than once | the blue screen opens and waits for a key of its own (the other two would have closed it again) |
| `general-next`: General mode was chosen for the next start | General mode is tried first, then the entry opens |
| `own-fallback`: the owner's custom.cfg has a `fallback` | it stays |
| `damaged-kernel`: the kernel file is cut short | the same "bad shim signature", the same text. Its last lines are for this case |
| `no-name`, `nvme-no-name`: the EFI partition has no name | the list of disks shows a path instead ([NVMe disk](pictures/disk-without-a-name.png); [cut off on 80 columns](pictures/80x25-disk-without-a-name.png)). From the NVMe disk the key was enrolled, and the TGOS kernel started |
| `two-disks` | [both are in the list](pictures/two-disks.png). [The wrong one](pictures/two-disks-wrong-one.png) has no such file: Esc, "Enroll key from disk" again, the other one |
| `counter-2`, `counter-0`: greenboot counts the starts of an update | the counter works as before; at 0 the older version is the default, and the entry is its fallback too |
| `screen-80x25`: the smallest text screen | GRUB's errors and the whole text fit ([menu](pictures/80x25-menu.png), [text](pictures/80x25-text.png)) |

## What a normal start measures

Four more events in PCR 8 and no other change: the same programs (PCR 4), the same files opened (PCR 9; `custom.cfg` itself has another content, of course), all other registers equal. Compared with one
start of the same system without the new lines: all 23 checks and the verdict are the same ([attestation.txt](attestation.txt)). The policy engine needed no change. A start that opened the blue screen
always ends in a restart, so it never reaches TGOS.

## The key file

The real unit on the real EFI partition ([log](update-and-key-file.txt), second half): another content is replaced; read-only, full, and no EFI partition each give one line in the journal or none, the unit
succeeds, an old file stays as it was, nothing lands in `/boot`, and no other file changes. Deleted before a shutdown: the shutdown writes it again.

*Added on 2026-12-15:* since the prover's F3 and F4: one run at a time, a random temporary name, only a regular file is read, and a different file on a full
partition is removed; `tgos bootentries status` exits 1 for a wrong key file ([FIXES.md](FIXES.md), UNIT).

## Different from the plan

- `$cmdpath` is always empty in Fedora's GRUB; the folder is in `fw_path`. The block uses both, one after the other.
- When the time is over, the menu comes back, not MokManager: that one gives up after ten seconds, and the PC would restart for ever.
- The certificate comes from the image of the system that starts next (`/usr/etc`), and from `/etc` only if it is not there.

## Limits

- Not tried on a real PC or with other firmware than OVMF. Of the 0.1.8 image only the boot files and the kernel have run here, not the whole system, and not its installer.
- The GRUB password was tried in the small VM only.
- After the update from 0.1.7 the entry is there from the first start of 0.1.8 on, not before it.
- Whoever sits at the keyboard can now open the key screen from the menu. (The entry's two commands could be typed on GRUB's command line before, too; concluded, not tried.) The key screen asks before it
  adds a key, a GRUB password protects the entry, and SB-3 (`tgos status`, attestation) fails for every key that does not belong.

## Files

[tests.txt](tests.txt): the unit tests (34 new ones; 39 fail on the code of 0.1.7), one fault at a time put into the new code (27 of 27 caught), and the same tests, GRUB's parser and
`systemd-analyze verify` inside the images of 0.1.7 and of the coming 0.1.8, which holds this section's code already.
[tools](tools): `boot-files.sh` and then `cases.sh` repeat the single cases in the lab container (they use the other files there), `key-file.sh` the conditions for the key file, `mutations.py` the faults;
`pcr8.py` compares a real event log with the tests' model of GRUB's measurements.
