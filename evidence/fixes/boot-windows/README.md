# "Boot Windows" in Steam may choose the next start, and nothing else (E-603, D-302, KI-348)

2026-12-23, for the version after 0.1.10.

## Why

On a PC with Windows next to TGOS, `boot-windows` tells the firmware to start Windows once, and restarts the PC. `ujust setup-boot-windows-steam` puts it into Steam. There nobody can type a password, so the recipe writes a rule for `sudo`. `boot-windows` needs one command, `efibootmgr -n XXXX`, and the rule gave more than that. This was read, not tried. The makers of the base get
the details first. They are added here afterwards.

## What was done

- `image/build/boot-windows.py` puts `^-n [0-9A-F]{4}$` behind the name in the recipe. `sudo` takes that as a regular expression for all the arguments together (since `sudo` 1.9.10). The build has `visudo` read the rule, and stops when the recipe or `boot-windows` is not the one that was read.
- `tgos-boot-windows-rule.service` looks at a PC where the recipe has been run before. It runs only where the file is there, changes only a file that holds the old rule and nothing else, and has `visudo` read the new one first.

## Seen

| What | Level | How |
|---|---|---|
| The changed recipe; the build stops at seven other forms of the base's two files, and at two of TGOS's own program; the program changes the old rule, and leaves five other contents and a link alone; a rule that `visudo` refuses never gets there | UNIT, 24 tests. All 30 planted faults are noticed | `tests/test_boot_windows.py` |
| The base's own `sudo` 1.9.17p2 with a second administrator account. With the new rule only `efibootmgr -n 0003` ran without a password | UNIT, in a layer over the unpacked base 45.20261221, in a cloud container, with a stand-in for `efibootmgr` | [output](on-the-base.txt), [program](on-the-base.sh) |
| The case `boot-windows-in-steam-may-only-choose-the-next-start` with the whole image and an entry named Windows in the VM's firmware: after the recipe `boot-windows` chooses it for the next start without a password; a second administrator needs the password for everything else; both hold after a restart too | VIRTUAL, on a PC with KVM: 8 of 8. The published 0.1.9 fails exactly the two that ask for the narrower right. | the output is added with the details |

**[UNTESTED]** on a PC with Windows, and in Steam itself.

## Review

A reader who had not written the change tried the rule with the base's `sudo` in 14 more ways and found nothing that it lets through. The reader found that the VM case would have failed on a healthy PC: `visudo` also looks at the mode of the file, and the base's recipe leaves it at 0644. The recipe sets 0440 now. The reader also corrected three smaller things in the case and the start-up program.

## What stays

A program of the person can still choose which entry of the firmware starts next. It has to be an entry that is there already, and with Secure Boot on, the firmware checks what it starts as always.
