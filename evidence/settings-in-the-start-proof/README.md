# The system's changed settings in the proof of a start (E-650, E-651, E-652)

For the version after 0.1.10. Decision [D-335](../../docs/decisions.md#d-335), requirement [TGOS-MB-5](../../docs/requirements-matrix.md), check K-14, known issues KI-375 and KI-376
([list](../../docs/known-issues.md)).

**Level.** The comparison, the word and the judge: UNIT. What a real installation changes by itself, and the word of whole starts: VIRTUAL. No PC has measured it.

**K-14 proves nothing yet.** It counts only together with K-11, and no release's initrd is marked for that ([KI-314](../../docs/known-issues.md)). The system's own files below `/usr` belong to that part, and the repair it waits for has not been reviewed.

## What a start measures now

Before anything of the system runs, TGOS's initrd compares `/etc` with the version's own copy, reads the places in `/var` from which a start takes services, programs and settings, and measures one word into PCR 11, between the start's security state and the deployment:

```
tgos-settings:v1;services=0;dropins=0;switches=0;loader=0;kernel=0;devices=0;rights=0;scripts=0;programs=0;extensions=0;mounts=0;other=0
```

| Kind | What counts, for example |
|---|---|
| `services`, `dropins`, `switches` | a unit that was added or changed; a part added to one; a start link, a preset, a unit that was switched off |
| `loader` | `ld.so.preload`, variables for every program, settings that name a library |
| `kernel`, `devices` | settings of kernel modules and of the kernel; rules for devices |
| `rights` | sudo, polkit, PAM, keys for SSH, where updates may come from; an account with root's number, or one of the version's accounts with another number, home folder or group |
| `scripts`, `programs` | shell code that root's programs read; everything in `/usr/local` |
| `extensions`, `mounts` | layers over `/usr` and `/etc`; a line in `/etc/fstab` that covers a part of the system, starts a unit or a program |
| `other` | every other difference in `/etc` |

A judge gets the numbers. The names stay in `/run/tgos-settings/changed` on the PC, which only root can read, and are gone when it is switched off.

## E-650: the comparison and the check (UNIT)

- `tests/test_settings.py` runs the initrd's script on small systems of its own, with the list of what a real installation changes (E-651), and the judge on the words. `tests/test_pin_initrd_scripts.py` runs the measuring script with the new word in its place.
- [planted_faults.py](planted_faults.py) puts 82 faults into copies of the scripts and of the check, one at a time. The tests notice every one.
- On the `/etc` of the unpacked desktop base (about 2,900 files) the comparison takes about 0.4 seconds on a cloud machine with warm files. The first version took 0.7. With nothing of the disk in memory, as at a start, it is 1.1 to 2.1 seconds: most of it is reading the files. In the VMs each protected start was 1.8 to 2.2 seconds longer, with the first version and with this one. On a real PC the time has not been measured.
- Older judges were tried with a log that has the new word: the code of 0.1.9 and of `dev` before this change reads no deployment there, so K-11 is `fail` and K-13 `unknown`, which do not count ([D-335](../../docs/decisions.md#d-335)).

**What a second review found in the first version.** It read the code and tried it with the tests' own system. Nine changes that a start reads were counted as zero, among them three that matter most: an option in `/etc/fstab` that starts a unit, a type of drive in `/etc/fstab`
whose mounting runs a program, and one of the version's accounts with a player's number. The others were places and names that were left out too widely. All were repaired, each with a test that fails without the repair.
It then read the repaired version and found two more. `/etc/fstab` as a link counted as zero, although systemd reads what the link leads to. So did a drive whose folder is a link: a line for `/mnt/games` covers `/etc/systemd/system` when `/var/mnt/games` leads there.
Both count now, and so does a link in the place of any file that the comparison passes over. 19 tests fail on the version before.

## E-651: what a PC changes by itself (VIRTUAL)

[what-a-pc-changes-by-itself.txt](what-a-pc-changes-by-itself.txt): `ostree admin config-diff` on a virtual PC from the installer, and on one from `bootc install`. The list decides what the comparison leaves out.

- Most of it is each PC's own: its name, language, keyboard, networks, SSH keys, accounts, marks of steps that are done.
- systemd writes two large files again at each version's first start, and not as the base ships them: `/etc/udev/hwdb.bin` and `/etc/ld.so.cache`. Every PC would have shown two changes. The image build now writes them in the same way.
- `uresourced` writes a share of memory and processor time below `/etc/systemd/system.control` for each account that logs in. The two PCs here had none, because nobody logged in at their screen. Its files were read in its source and written with `systemctl set-property` in the VM case below.
- Nobody had logged in at the screen of these two PCs. The first login brings two more changes, which the VM case below found: the printer service waits behind a socket until a program asks for printers, which happened then. `cupsd` gives the folder `/etc/cups` to its group `lp`, and a service of the
  base that runs before it (`foomaticrip-upgrade`) writes an empty list, `/etc/foomatic/hashes.d/hashes.foomatic-opt-update`. Every PC in use would have shown them, so exactly these two are left out: the folder with this group, and the list while it is empty.
- An update changes four more files by itself ([what we found](what-an-update-writes-again.txt)). ostree builds SELinux's policy again in every new version, with the same rules in another order, and counts how often it did (`policy.kern`, `policy.35`, `commit_num`).
  The base of 0.1.9 wrote `/etc/crypto-policies/config` at each start as the single word `DEFAULT`, without the comments, and the file stays after an update. Every updated PC would have shown four changes for good. The image build now ships the policy as ostree builds it.
  The counter is left out, and so is the policy for encryption while it says `DEFAULT`. Any other policy counts.
- **Not seen:** a PC that was updated many times, or moved over from Bazzite; a PC on which somebody has set up a printer or Bluetooth, and one with the NVIDIA edition.

## E-652: whole starts (VIRTUAL)

The case [`settings-in-the-start-proof`](../../lab/edge-cases.py) changes the settings of a virtual PC as root between protected starts and asks a verifier after each. K-11 can pass there, because the case adds the PC's own deployment to the verifier's list.

| What root did before the start | The word about the settings, beside the lab's own changes | The word about the deployment | K-11 | K-14 |
|---|---|---|---|---|
| nothing | nothing more | the version's digest | `pass` | `warn`, for the lab's own changes |
| a login at the screen (first the login screen, then a desktop for a minute), and the files that `uresourced` writes for each account | nothing more | the version's digest | `pass` | `warn`, the same |
| two units, a drop-in and a start link | `services` +2, `dropins` +1, `switches` +1 | the version's digest | `pass` | `warn` |
| a `/var` of its own on the same disk, with a program in `/usr/local/bin` | `programs` +1, `other` +1 (a copy of `/etc/fstab`) | the version's digest | `pass` | `warn` |
| `ostree admin unlock --hotfix`, and a program in `/usr/bin` | `tgos-settings:unreadable` | `unpinned:usr-covered` | `fail` | `unknown` |

- **Before the change** ([record](vm/before-the-change.txt), a developer build with the initrd of 0.1.10): there is no word about the settings, and with the layer over `/usr` the word about the deployment was still the version's digest. The program in the layer ran, and K-11 said `pass` (KI-376).
- **What the login found** ([record](vm/a-login-finds-the-printer-service.txt)): the first run with a login at the screen failed, because the start after it counted the two changes of the printer service (see E-651). Everything else in that run was as in the table.
- **With the change** ([record](vm/with-the-change.txt), all 50 checks passed): the table above.
- **What the update found** ([record](vm/an-update-finds-the-policy.txt), the case [`settings-in-the-start-proof-after-an-update`](../../lab/edge-cases.py) on a PC with 0.1.9): the first run failed. As expected, `/etc/udev/hwdb.bin` and `/etc/ld.so.cache` counted at the first start and no longer at the next one.
  Four more files counted at both, see E-651. The list also has the lab's own registry and key, which the case did not know yet.
- **After the repair** ([record](vm/after-an-update.txt), all 5 checks passed): at the first start after the update from 0.1.9 the initrd found `/etc/ld.so.cache` and `/etc/udev/hwdb.bin` beside the lab's own changes, at the next start nothing. That build also had the guard of the memory
  ([D-345](../../docs/decisions.md#d-345)) in its initrd, so the security word there is version 3.

## What it does not show

- What a changed setting does, or whether it is bad. A printer's driver, a tool for a mouse and a game's own anti-cheat (`/var/lib/extensions/easyanticheat_eos.raw`) are changes too.
- A later change of a program that an added service starts, while the number stays the same.
- The programs that a person's own account starts after the login, and programs from Flathub and Homebrew.
- Who may use root's rights on this PC, and the passwords: every PC has its own.
- What root does after the start.
