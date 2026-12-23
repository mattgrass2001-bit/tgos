# Nothing out of Homebrew's folder runs for another account than its owner (E-558, E-559; D-278, D-279; KI-324)

2026-12-23, for 0.1.10.

## What the base does

Homebrew installs programs for the terminal without root. At the first start `brew-setup.service` unpacks it into `/home/linuxbrew` and gives the folder to the account with the number 1000, the first one. So that people find the programs, three files of the base have each shell run something out of that folder:

| File | When | What it runs |
|---|---|---|
| `/etc/profile.d/brew.sh` | at each login, when a desktop starts, in each terminal window | the program `brew` |
| `/etc/profile.d/brew-bash-completion.sh` | in each terminal window | all files in Homebrew's folder for completions |
| `/usr/share/fish/vendor_conf.d/ublue-brew.fish` | the same for the shell `fish` | the program `brew` |

None of them asks whose shell it is. The files belong to the first account, so a harmful program of that account can change them, and then runs as whoever logs in next: another person of the PC, or root, when an administrator opens a shell of root. `/etc/sudoers` also names the folder last in `secure_path`, so `sudo NAME` runs a program from there when the
system has none of that name.

**The daily update.** `uupd` runs as root and also updates Homebrew's programs. Its part for that trusts something that the first account controls. This was read in its source on 2026-12-23; the program of the base has the same functions, by their names. It was not tried, and what exactly is wrong goes to the makers of `uupd` before it stands here.

## What was done

- `/usr/libexec/tgos/tgos-own-homebrew` answers whether Homebrew's folder is the account's own. It never says yes to root. It looks at the upper folder too, because the owner of `/home/linuxbrew` can put something else in the place of `.linuxbrew` at any moment. `/home` belongs to root.
- `image/build/homebrew-owner.py` has the three files ask it before they run anything, and takes the folder out of `secure_path`. It stops the build when one of the three is not the file that was read, or when a file for logins, services, the menu or `ujust` names the folder in a new way. Nine files may, each with the lines that were read: three units that work as the first account or before anybody has logged in, and six that start `brew` for whoever asks for it with a click or with `ujust`.
- `ujust setup-sunshine` has root run `/usr/libexec/sunshine-postinst`, which found the program that Homebrew installed through `secure_path`. It names Homebrew's folder itself now.
- The same step switches off `uupd`'s part for Homebrew in `/usr/lib/uupd/config.json`, and the build asks `uupd config-dump` whether that arrived. `tgos-homebrew-update.service` updates Homebrew's programs after each successful update of the system. It starts as account 1000 and never has another account's rights.

## What changes for people

- For the first account nothing, except that `sudo NAME` does not find a program of Homebrew. `sudo "$(command -v NAME)"` does.
- A second account does not find the programs that the first one installed, and `ujust clean-system` says so with an error for `brew`. Whoever trusts them adds this line to their own `~/.bashrc`: `eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv)"`.
- Homebrew's programs are updated after the system, not with it. `ujust update` ends before that, and `journalctl -u tgos-homebrew-update` shows it. When the update of the system fails, they wait for the next one.
- A file `/etc/uupd/config.json` that somebody has made replaces the setting. It needs `"brew": {"disable": true}` too.
- Whoever has changed `/etc/sudoers` or one of the two files in `/etc/profile.d` keeps the old text after the update.

## What stays

- A second account that asks for a program of Homebrew, with a click in the Bazzite Portal or the shop or with `ujust`, still runs the first account's files.
- When somebody sets up Sunshine from Homebrew, root gives that file of the first account the right to see the screen.
- A program of an administrator's own account can change that person's `~/.bashrc`, and wait there for the next `sudo`. No Linux desktop prevents that today, and this change does not either.

## Seen

| What | Level | How |
|---|---|---|
| The answer for 16 combinations of owners; the shells' files run nothing without a yes; the changed lines; the build stops at what nobody has read | UNIT, 59 tests with those for the update. All 42 planted faults are noticed | `tests/test_homebrew_owner.py` |
| The base's own `bash`, `fish`, `sudo` and start of a desktop session (`wayland-session` of its login manager), for the first account, a second one and root. Stand-ins for `brew` and for an installed program wrote down who ran them. Before: 13 of 13 ways ran them, 9 of these as somebody else than the owner. After: only the owner's four | UNIT, in a layer over the unpacked base 45.20261221, in a cloud container | [output](on-the-base.txt), [program](on-the-base.py) |
| The base's `uupd` reads the changed setting: `modules.brew.disable` is `true` | UNIT, in a layer over the unpacked base | `uupd config-dump` |
| The case `homebrews-folder-is-run-only-for-its-owner` with the whole image and the real Homebrew: its owner has `brew` in a new terminal; root, `sudo` and a second account, also at the start of its desktop, run nothing out of the folder; after `uupd` the service updates Homebrew as account 1000. The published 0.1.9 fails six of the ten checks, as expected | VIRTUAL, on GitHub's machines with KVM: 10 of 10, twice | [this build](vm/this-build.txt), [the same change on the base and the files of 0.1.10](vm/base-of-0.1.10.txt), [0.1.9](vm/0.1.9.txt) (colour codes removed) |

**[UNTESTED]** on a PC, and with Sunshine from Homebrew. Also where account 1000 is gone but Homebrew is there: the service then probably fails, and changes nothing.

## Review

An independent reader, who did not write the change, read the first version and tried it with the real Homebrew 7.0.21 of the base in a layer over the unpacked base. The answer of `tgos-own-homebrew` was right in every case that the reader thought of, `brew upgrade -y` and `HOMEBREW_NO_SUDO` are known to this Homebrew, and `OnSuccess=` fits the other settings that TGOS has for `uupd`. The reader found:

- that `ujust setup-sunshine` would have lost a step without a word. It keeps it now;
- two folders with files that name Homebrew and that the build did not look at, and that a known file could have changed unseen. The build looks at both, and at the lines of each known file;
- that the VM case would have failed on a healthy PC in two places, and could have passed for a wrong reason in two others. It is corrected, and no longer says anything about the login screen, where SELinux refuses it anyway;
- sentences that promised too much.

The change is [described for Universal Blue](../../../docs/upstream/homebrew-other-accounts.md), whose package brings the three files.
