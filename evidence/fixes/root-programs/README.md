# Programs that run as root whoever starts them (E-546; D-268; KI-117)

2026-12-23, for the version after 0.1.10.

A setuid program runs as root, whoever starts it. A flaw in one of them is enough to make any program root, and such flaws were found again and again, in `pkexec` and `sudo` too. Since [D-231](../../../docs/decisions.md#d-231) the build has a list of every such program and stops at a new one. The list said
why each program exists. It did not ask whether anything here needs it.

## What was looked at

For each program on the list that runs as root, and for the network tools among those with file capabilities: which files of the base name it (services, menu entries, udev's rules, polkit's, `ujust`'s recipes, scripts and programs in `/usr/bin` and `/usr/libexec`), what it does for a person without root, and what stops without it. The base was 45.20261221, unpacked.

| Program | Who calls it in the base | Result |
|---|---|---|
| `grub2-set-bootflag` | Fedora's `grub-boot-success.service`, which TGOS skips (D-113) | right taken |
| `chage` | AccountsService, as root | right taken |
| `gpasswd` | one of Bazzite's recipes, behind `sudo` | right taken |
| `chfn`, `pam_timestamp_check`, `clockdiff`, `dbus-daemon-launch-helper` | nobody | right taken |
| `lxc-user-nic` | LXC's library, for a container without root; the base allows nobody a network card (`/etc/lxc/lxc-usernet` is absent) | right taken |
| `gst-ptp-helper` | GStreamer's network library, for a program that asks for the clock PTP; none of the image was found | right taken |
| `arping` | dracut's network scripts, as root | right taken |
| `vmware-user-suid-wrapper` | its own entry in `/etc/xdg/autostart` | right taken |
| `Xorg.wrap` | the NVIDIA edition only: X.org's server; that base has no session that uses it | right taken, after its manual. The program was run on that base's files: it took the bit from this one too |
| `mount.nfs`, `newgrp` | the file manager through `mount`; people, after guides | stays |
| `mtr-packet` (a capability) | `mtr`, which shows where a connection loses packets. Without the capability no station on the way answered in a try with three network namespaces | stays |
| `lockdev`, `utempter` (a group's rights, not root's) | cameras on a serial port; `tmux` | stay |
| `sudo`, `su`, `pkexec`, `polkit-agent-helper-1`, `passwd`, `unix_chkpwd`, `mount`, `umount`, `fusermount`, `fusermount3`, `nvidia-modprobe` | the desktop, Flatpak, AppImages, NVIDIA's driver | stays |

**One of them gave away more than it should, without a flaw.** `grub2-set-bootflag boot_success` writes to GRUB's environment that this start went well. TGOS counts the starts of an update that has not passed its check, and GRUB goes back to the version before after four of them. GRUB does not count the start
after one that says that it went well. A program that says so at each start keeps the count from ending, where `/boot` is writable and the start gets as far as a login. TGOS already keeps Fedora's service from doing so by accident ([KI-117](../../../docs/known-issues.md)).

## What was done

`image/build/root-programs.py`: twelve names moved from the list of what stays to the list of what is taken. The program now takes file capabilities too. The check of the finished image (`--check`) stops a build in which one of them has its right again.

## Seen

| What | Level | How |
|---|---|---|
| The twelve lose their bits and capabilities, the rest keeps them, a link in the place of one is not followed, and a capability is really gone from a real file | UNIT | `tests/test_root_programs.py` |
| A whole PC | VIRTUAL: 7 of 7 checks with a developer build ([output](vm/this-build.txt)). The published 0.1.9 fails 2 of them: 11 programs more have their rights, and a program without root set GRUB's flag ([output](vm/published-0.1.9.txt)) | the VM case `programs-that-run-as-root-for-anybody`: the running PC's programs against the list, GRUB's flag without root and with it, the tools behind `sudo`, containers without root |

## Not shown

- The NVIDIA edition on a PC, and an X server there.
- A VMware guest, LXC containers without root, and a sound studio's clock.
- That the programs that keep their right have no flaw. The list says that somebody knows why they are there, not that their code was read.

## Review

A second reader, who did not write the change, found no caller of the twelve in the base that breaks, and ran the base's own programs without their rights. The VM case was wrong in three ways and was changed. It had expected an error from `grub2-set-bootflag`, which ends without one. It would have passed on
a PC where nobody can write to `/boot`; now root must be able to. And a look at failed services could not have failed, so it is gone. The reader also corrected what the records said about the count of starts, the numbers for the NVIDIA edition, and `chfn`.
