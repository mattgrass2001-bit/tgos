# Universal Blue's Homebrew package: every account runs files of the first one

**Status: a draft, not filed.** The maintainer decides whether and from which account.

**How to send it.** To [ublue-os/brew](https://github.com/ublue-os/brew), and because it is about security in private: the tab "Security", then "Report a vulnerability", if the project has switched it on. TGOS's list of [known issues](../known-issues.md) (KI-324) says the same in public, in words; the report should say so. What the project says about texts made
with an AI was not looked up: look before filing, and say that an AI helped.

**Look first** whether a current version still has it. The three files on the `main` branch were the same as in Bazzite 45.20261221 on 2026-12-23. The issues there were not searched.

TGOS's record: [E-558](../../evidence/fixes/homebrew-owner/README.md).

> **Title:** `brew.sh` runs `brew` for root and for other accounts, from a folder that belongs to UID 1000
>
> `brew-setup.service` gives `/home/linuxbrew` to 1000:1000. `/etc/profile.d/brew.sh` then runs `/home/linuxbrew/.linuxbrew/bin/brew shellenv` in every login shell and in every interactive one. `brew-bash-completion.sh` reads files from the same folder into interactive shells, and `ublue-brew.fish` does the same for fish. Login managers read `/etc/profile`
> when a session starts, so it happens for each desktop login as well.
>
> So whatever can write as UID 1000 can have its own code run as any other account that logs in, and as root when somebody opens a shell of root (`sudo -i`, `su -`). Seen on Bazzite 45.20261221 with a stand-in for `brew` that writes down who runs it. Bazzite's `/etc/sudoers` also has `/home/linuxbrew/.linuxbrew/bin` in `secure_path`.
>
> A way out: do nothing for root, and for others only when the folder is their own:
>
> ```sh
> [ "$(id -u)" != 0 ] && [ -O /home/linuxbrew ] && [ -O /home/linuxbrew/.linuxbrew ]
> ```
>
> The upper folder matters, because its owner can replace the lower one. Other accounts then have to add `brew shellenv` to their own shell's file if they want the programs.
