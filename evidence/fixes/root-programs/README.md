# Programs that run as root whoever starts them (E-546; D-268; KI-117)

2026-12-23, for the version after 0.1.10.

A setuid program runs as root, whoever starts it. A flaw in one of them is enough to make any program root, and such flaws were found again and again, in `pkexec` and `sudo` too. Since [D-231](../../../docs/decisions.md#d-231) the build has a list of every such program and stops at a new one. The list said
why each program exists. It did not ask whether anything here needs it.

## What was looked at

For each program on the list: which files of the base name it (services, menu entries, udev's rules, polkit's, `ujust`'s recipes, scripts and programs in `/usr/bin` and `/usr/libexec`), what it does for a person without root, and what stops without it. The base was 45.20261221, unpacked.

| Program | Who calls it in the base | Result |
|---|---|---|
| `grub2-set-bootflag` | Fedora's `grub-boot-success.service`, which TGOS skips (D-113) | right taken |
| `chage` | AccountsService, as root | right taken |
| `gpasswd` | one of Bazzite's recipes, behind `sudo` | right taken |
| `chfn`, `pam_timestamp_check`, `lxc-user-nic`, `clockdiff`, `gst-ptp-helper`, `dbus-daemon-launch-helper` | nobody | right taken |
| `arping` | dracut's network scripts, as root | right taken |
| `vmware-user-suid-wrapper` | its own entry in `/etc/xdg/autostart` | right taken |
| `Xorg.wrap` | the NVIDIA edition only; that base was not unpacked here | right taken, after its manual |
| `mount.nfs`, `newgrp` | the file manager through `mount`; people, after guides | stays |
| `sudo`, `su`, `pkexec`, `polkit-agent-helper-1`, `passwd`, `unix_chkpwd`, `mount`, `umount`, `fusermount`, `fusermount3`, `nvidia-modprobe` | the desktop, Flatpak, AppImages, NVIDIA's driver | stays |

**One of them gave away more than it should, without a flaw.** `grub2-set-bootflag boot_success` writes to GRUB's environment that this start went well. TGOS counts the starts of an update that has not passed its check, and GRUB goes back to the version before after four of them. A program that says
"this start went well" at each start ends that count. TGOS already keeps Fedora's service from doing so by accident ([KI-117](../../../docs/known-issues.md)).

## What was done

`image/build/root-programs.py`: twelve names moved from the list of what stays to the list of what is taken. The program now takes file capabilities too. The check of the finished image (`--check`) stops a build in which one of them has its right again.

## Seen

| What | Level | How |
|---|---|---|
| The twelve lose their bits and capabilities, the rest keeps them, a link in the place of one is not followed, and a capability is really gone from a real file | UNIT | `tests/test_root_programs.py` |
| A whole PC | @@SEEN546@@ | the VM case `programs-that-run-as-root-for-anybody`: the running PC's programs against the list, GRUB's flag without root, the tools behind `sudo`, containers without root, the failed services of a desktop's login |

## Not shown

- The NVIDIA edition on a PC, and an X server there.
- A VMware guest, LXC containers without root, and a sound studio's clock.
- That the programs that keep their right have no flaw. The list says that somebody knows why they are there, not that their code was read.
