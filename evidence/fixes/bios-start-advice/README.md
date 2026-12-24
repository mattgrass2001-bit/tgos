# The advice on a PC that started the old BIOS way (IN-12)

2026-12-24, for the version after 0.1.10. Level: **UNIT**. This page is about `tgos status`, the dashboard, `tgos why` and `tools/switch-from-bazzite.py`. The installer has a page of its own.

## What was wrong

A PC with CSM (Legacy) on can start TGOS's stick, and Bazzite's, the old BIOS way. The system that is installed then has no EFI partition. It never starts by UEFI, and Secure Boot exists only there. `tgos status` said "Enable Secure Boot in firmware
setup" and "check that the PC starts in UEFI mode" all the same. Whoever does that has a TGOS that would not start any more. That was read, not run. `switch-from-bazzite.py` gave the same advice and switched.

Read in Anaconda 45.30-1 ([platform.txt](platform.txt)):

- After a BIOS start its own layout has a "BIOS boot" partition of 1 MiB and `/boot`. After a UEFI start it has an EFI partition of 500 MiB and `/boot`.
- After a UEFI start it takes an EFI partition only on a disk with a GPT. A Windows that starts the BIOS way is on a disk with an MBR.

So the way back is a new installation. Making an EFI partition, the boot programs on it and the entry in `/etc/fstab` by hand on a running system would be possible for an expert. It is not a step for a player, and we did not try it.

A Windows that was installed the old way does not start while CSM is off. There are two cases:

- **On a disk of its own,** Microsoft's `mbr2gpt` converts it ([Microsoft's page](https://learn.microsoft.com/windows/deployment/mbr-to-gpt)). In a running Windows it needs the option `/allowFullOS`, BitLocker has to be suspended first,
  and the conversion cannot be undone. So saving the files stands before it, and the text points to Microsoft's page.
- **On the same disk as TGOS** it cannot be converted. The installation puts GRUB in the place of Windows' start code, and GRUB's menu has no entry for Windows: seen with the base's own `bootupd` on a file with an MBR
  ([shared-disk.txt](shared-disk.txt), made with [tools/shared-disk.sh](tools/shared-disk.sh)). So nothing starts that Windows any more, and the tool runs in Windows. `mbr2gpt` also refuses a disk with partitions of a kind that Windows does not know, with an extended partition or with more than three
  primary ones (Microsoft's page). A person there has to put Windows' start code back and take TGOS off that disk first. A wrong step can cost that Windows, so the text says to change nothing and to ask first.

## What was done

- `collectors.started_by_uefi()` looks whether the kernel made `/sys/firmware/efi`. Without it, `tgos status` calls `checks.without_uefi()`, which gives the checks that need a UEFI start (MB-1, MB-2, SB-1, SB-2, SB-3, K-1, K-6) their advice:
  SB-1 the whole text, `REMEDIATION["bios_start"]`, and the others one line that points at SB-1. The dashboard, both views, and `tgos why` show what `tgos status` saved, so they follow. The simple view has its own plain words, once, and
  "same step as above" for the others. Where SB-1 does not fail, nothing changes: that PC started by UEFI.
- Only the advice changes. The statuses, the details, the evidence and the verdict are the same to the letter. `evaluate()`, which the verifier uses too, knows nothing of it, the evidence that a PC sends has no new field, and a verifier's advice stays as it was.
- `switch-from-bazzite.py` stops before it looks at anything else, says why, changes nothing and ends with 1. There is no option to go on: the PC would keep a start that can never meet the requirements, which is what a person switches for.

![The page Overview with this advice, at twice the size](overview.png)

The picture shows a saved result of a machine without a TPM, so its first line, the line about a virtual machine and the two lines below SB-1 do not belong to the advice.

## What this does not do

- It does not give the steps for a Windows on the same disk as TGOS. They belong in the guide, which has no such section yet. Until then the text sends people to the project's page for questions.
- `mbr2gpt` was not run, and no real Windows was on the disk of [shared-disk.txt](shared-disk.txt).
- The advice is long. It has to name the files before the conversion and Windows before CSM, or it costs somebody their files or their Windows.
- Whether `bootc switch` works on a Bazzite that starts the BIOS way was not run. The image holds GRUB for a BIOS (`usr/lib/grub/i386-pc`) and the switch does not write a boot loader, so we expect that TGOS would start, the old way.
- No PC and no VM started TGOS the BIOS way for this page.

## Seen

| What | Level | How |
|---|---|---|
| `tgos status --json` without UEFI differs from the one with UEFI in the advice of these checks and in nothing else, without a record of the start and with a record like a BIOS writes it. No text sends the person to switch Secure Boot on. The simple view and the report about a game say it in plain words | UNIT | `tests/test_bios_start.py`. The file does not load on the code before, which has no such advice. With the call in `cli.py` taken out or made for every PC, with any check left out of the list, with the advice given to a warning too, with the whole text at every check, and with a status changed along with the advice, a test fails each time |
| Every section of the guide that a text of `src/tgos` or of the switch script names is there | UNIT | `tests/test_linkcheck.py`; fails with the link or with the heading changed |
| What a BIOS installation does to a Windows on the same disk: its start code is gone, GRUB's code lies where a GPT belongs, the boot menu has no entry for Windows | UNIT, `bootupd` of the base on a file | [shared-disk.txt](shared-disk.txt) |
| `tgos status` with the base's Python on a machine without `/sys/firmware/efi`, before and now | UNIT | [status.txt](status.txt) |
| `switch-from-bazzite.py` without `/sys/firmware/efi` runs no command, asks nothing, writes nothing and ends with 1, also with `--yes` and `--dry-run` | UNIT, with stand-ins | `tests/test_switch_from_bazzite.py`; fails on the code before |
| The script itself, started with `--dry-run` there, stops with this text and 1 | UNIT | [status.txt](status.txt), its last part |

## Review

A second review tried to break the first form of this change. What it found, and what was changed:

- **The steps could not be followed when Windows is on the same disk as TGOS,** and saving the files stood after a conversion that cannot be undone. Both held. The three texts now begin with the files and treat the two cases apart. We ran the
  installation of the boot program again ourselves ([shared-disk.txt](shared-disk.txt)).
- **"Convert it with mbr2gpt" was not enough to do it.** Held. The texts name Microsoft's page, and in the dashboard it is a link. The command itself is not on the screen: its options and BitLocker need a page, not a sentence.
- **The tests did not see SB-3 left out of the list, a warning that gets the advice, or a link to a section that the guide does not have.** Held. Each has a test now. This page had claimed the first.
- **The whole text stood four times in the output of `tgos status`** on a PC whose BIOS keeps a record of its start. Held. Now only SB-1 has it.
- **"Had a PC that did not start any more" sounded as if somebody had seen it.** Held, corrected above.
