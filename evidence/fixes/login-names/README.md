# A login name that the system uses itself (DB-04)

2026-12-24, for version 0.9. Level: **UNIT**, with Anaconda's own check in a container. The case `text-mode-next-to-windows` of the lab types such a name first.

## What was wrong

The two images have 89 names of accounts and groups of their own, such as `power`, `video`, `users` and `wheel` (`nvidia-persistenced` is only in the one for NVIDIA cards). The page "User Creation" of the installer took 75 of them. Later `useradd` refuses the name, because a group with it exists. Anaconda writes a
warning in its log and goes on, and the installation ends as a success. The new system has no account, so nobody can log in, and nothing says why.

## What was done

Anaconda itself refuses a login name that is a folder in `/` of the installer. The words are "User name is reserved for system: power". So the installer's defaults make an empty folder in `/` for each of the 89 names before any page opens. The folders are
in the installer's memory and never on the PC. Nothing of Anaconda is changed, and both modes use the same check.

The names are in `image/installer/product/usr/share/anaconda/tgos-taken-names.txt`. The build of the image compares the list with the accounts and groups of the finished image and stops when one is missing, for example after a new base.

## Seen

| What | Level | How |
|---|---|---|
| Anaconda 45.30 took 75 of the 89 names. With the folders it takes none, and it still takes ordinary names such as `anna` and `power2` | UNIT, Anaconda's own function | [check.txt](check.txt), made with [check.py](check.py) |
| The defaults on the finished medium make the folders, also on a PC that starts by UEFI, and not for a rescue | UNIT | `tests/test_interactive_iso.py` |
| The build stops when the system uses a name that the list lacks | UNIT, and one real build: the first list lacked `nvidia-persistenced`, and the build for NVIDIA cards stopped with that name | `tests/test_installer.py`, [the build](https://github.com/mattgrass2001-bit/tgos/actions/runs/51670001799/job/159719750169) |

A name of the system in the field for groups had the same end: Anaconda looks there only at the spelling, and later makes neither the group nor the account. The installer's last script looks for an account that has a password and stops with plain words when there is none (UNIT, `tests/test_interactive_iso.py`). It does not save that installation.

Left: with a password for `root` and no other account the installer goes on, by its own rules (IN-71 in [the third round](../../edge-case-rounds/round-3-install-and-disks.md)). Such a system has no account for the desktop.
