# Bazzite's name in TGOS (E-835 to E-839)

TGOS is built on [Bazzite](https://bazzite.gg), and up to 0.1.10 most of the system called itself Bazzite: the welcome window, the greeting in a terminal, the page About this System, the app store, the updater. A player who had installed TGOS read "Welcome to Bazzite",
and was sent to Bazzite's chat for help with a system that Bazzite's people do not know.

The rule, [D-420](../../docs/decisions.md#d-420): what the system says about itself says TGOS. Bazzite's name stays wherever leaving it out would make its work look like ours, and wherever a program goes by it.

**Level:** UNIT for the list as a whole, VIRTUAL for what a person meets at the first login. The texts were changed in two unpacked images: TGOS's desktop developer build `dev-g59f3635`, on the base Bazzite 45.20261221, and Bazzite's own NVIDIA image of that base, without TGOS's other changes. The programs that show the texts were opened from the
first in a container, on a computed screen. Then a whole virtual PC was installed from an image with these changes, and a person's first login was gone through there by automated input ([below](#on-a-whole-virtual-pc-e-836)). It has not been seen on a real PC yet.

## How the places were found

Every file of the image that a person can meet was searched for the name: programs and scripts that print something, menu entries, notices, pages, settings, the recipes that `ujust` lists, the texts of the start, and the installer. For each place we looked up what reads it
before it was touched. `image/build/own-name.py` now does the changes in each build and searches again: a place that is neither changed nor on its list of reasons (`KEEP`) is named in the log of the build, where whoever changes the base looks for it ([Changing the base](../../docs/build-and-test.md#changing-the-base)).

`tests/test_own_name.py` reads TGOS's own programs in the same way.

## Changed

109 texts in the desktop image and 111 in the NVIDIA one. The image lists the changed files in `/usr/share/doc/tgos/changed-files.txt`, as their licenses ask.

| Where | Up to 0.1.10 | Now |
|---|---|---|
| KDE's page About this System | "Bazzite", bazzite.gg | "TGOS", "Version 0.1.10, built on Bazzite 45 Desktop Edition" (with the number of the version that runs, and "pre-release" for a developer build), TGOS's page ([picture](screens/about-this-system.png)) |
| The app for the first steps | "Bazzite Portal", in the menu, the window and KDE's search | "Setup Portal", with a name in each language that had one. Who types "bazzite" or "portal" finds it too |
| Its page Welcome | Bazzite's documentation, chat, forum and Reddit group | TGOS's help page, Bazzite's handbook (named as such), TGOS's page for questions, and what is new ([picture](screens/setup-portal.png)) |
| Its other pages | "Manage Bazzite", "Bazzite CLI", "Bazzite Updater", "Rollback to the prior Bazzite deployment" | "Manage your system", "Command line extras", "System Updater" (the app's real name), "How to go back to the previous version" |
| Three of its buttons | "Move to the stable update track", "... testing ...", "Move to a 'verified' image" | Gone. They are about Bazzite's images. On TGOS the first two only explained that, and the third said that nothing is to be done. The button about the previous version only explains too, and now says so |
| The greeting in a terminal and its tips, English and Swedish | "Welcome to Bazzite", links to Bazzite's issues, Discord and Bluesky | "Welcome to TGOS", TGOS's help and issues, and the handbook "of Bazzite, which TGOS is built on" |
| `fastfetch`, `sysin` | "bazzite:stable", "bazzite version" | "TGOS 0.1.10", "tgos version" |
| System Updater, the page Announcements | The news of Bazzite, with versions that TGOS does not have | The release notes of TGOS ([picture](screens/updater-news.png)) |
| System Updater, the page about the system | "The operating system for the next generation of gamers", home page "Unknown" | "A gaming system built on Bazzite", TGOS's pages, both copyrights, and Bazzite's makers, each as "Maintainer of Bazzite" ([picture](screens/updater-about.png)) |
| The app store (Bazaar) | "Bazzite recommends ..." in the warnings before JetBrains' programs, Visual Studio Code and VSCodium are installed, in nine languages, and in the one for Visual Studio Code a paragraph and a button about Bazzite DX, another system | "TGOS recommends ...". The button and its text are gone: following them would have replaced TGOS |
| Notices and announcements | "Bazzite" as the sender, "Bazzite noticed that ..." | "TGOS" |
| Two announcements about Bazzite's own past | "Fcitx5 has been removed from the Bazzite image", "Sunshine will soon be removed ..." | "Fcitx5 is not part of TGOS", in four languages. The other is taken out: no version of TGOS ever had Sunshine |
| `ujust` and other commands | "send them to Bazzite Support", "Update Bazzite with ...", Bazzite's issues | whoever helps you, "Update TGOS with ...", TGOS's issues. `ujust changelogs` shows the notes of TGOS's newest version |
| The menu | "Discourse", Bazzite's forum | Hidden |
| The PC's name, if the one that was chosen is too long | `bazzite` | `tgos` |
| Descriptions of two services, which the start can show | "Configure Bazzite for current hardware" | "Configure the system for current hardware" |
| TGOS's own texts | "TGOS and Bazzite start with Secure Boot on only if ...", "Bazzite's FAQ says that a Windows game library is unsupported there ..." and three more | What TGOS does |

A tip said that the system "deduplicates files across your entire drive". Neither TGOS nor Bazzite does that by itself (the service has to be switched on), so the sentence went.

## Kept, and why

| What | Why |
|---|---|
| "Built on Bazzite" on both pages about the system and in the greeting, the list of its makers, their copyright | The credit |
| The offline handbook, the menu entry Documentation that opens it, and every link to docs.bazzite.gg | It is their work, and it is about their parts |
| Licenses, copyright notices, package descriptions, the maker's name in the password window ("Vendor: Bazzite") | Theirs, and true |
| "Bazzite's own tool" for the readiness check of Easy Anti-Cheat games; "Epic's guide for Bazzite"; whose key signs a driver | Without the name the sentence would claim the work, or name a page that does not exist |
| "Bazzite Buddy" (a plugin), "Bazzite Breeze" (a theme), "with added Bazzite tweaks" (power profiles) | Names of their works |
| Names of files, packages, services, `ujust` recipes and folders | Programs and guides go by them. They are not sentences |
| `ID_LIKE`, `VARIANT_ID` and the version in `/usr/lib/os-release`, `/usr/share/ublue-os/image-info.json` | Programs read them to know what they run on. System Updater also lists the last one (see Limits) |
| What players and publishers wrote, quoted in the list of games | Quotations |
| "TGOS (Bazzite-based)" where a text tells which line of the boot menu to choose | That is what the menu says (next section) |

The Portal's Polish translation (`usr/share/yafti/locale/pl.yml`) still says Bazzite. No program of this base reads it.

## After 0.9, because it changes the start or its proof (KI-480)

| What a person sees | Where it comes from | Why not now |
|---|---|---|
| "TGOS (Bazzite-based)" in the boot menu, in `fastfetch`, `hostnamectl` and System Updater | `PRETTY_NAME` in os-release | The names of the boot menu's entries are part of what the security chip records at a start. The guide, the help page and the dashboard name the line too |
| "Bazzite" in the BIOS's list of what to start | bootupd takes it from `/usr/lib/fedora-release` ("Bazzite release 45") when TGOS is installed | The file is also in the initramfs, which is measured and stands in the lists of the verifier. An entry that a PC already has keeps its name |
| The logo's name (`LOGO`), the CPE name and the support pages in os-release | `image/build/branding.py` | os-release is copied into the initramfs |

## Pictures

Logos, wallpapers and icons are not part of this: they belong to TGOS's new look. The start button, the login screen, the logo on both pages about the system, the start's picture and the wallpapers are still Bazzite's or Fedora's (KI-16).

## What was run

- `own-name.py` on the unpacked desktop image: "109 texts changed, 0 not found, 0 place(s) left without a reason". On Bazzite's NVIDIA image without TGOS's own changes: "111 texts changed, 0 not found, 2 place(s) left without a reason"; the two are tips about going back, which TGOS replaces earlier in a real build.
- In GitHub's trial builds of both whole images (2026-12-24, commit `90548f20`): "109 texts changed" in the desktop image and "111 texts changed" in the NVIDIA one, each with "0 not found, 0 place(s) left without a reason".
- KDE's About this System, Setup Portal and System Updater were opened from the changed files. System Updater got its news from a test server on the same computer: a feed in the form of GitHub's, made from the real release notes. GitHub's own feed was read later, on the virtual PC.
- In a terminal: the greeting, `fastfetch`, `sysin`, `ujust --list`, `brh rollback`; and the name of the search in KDE's list (`krunner --list`).
- The command inside `ujust changelogs`, against GitHub: it gave the notes of 0.1.10. Afterward it got three repairs (RL-68, E-837, UNIT): the version's name stands above its notes, a version whose release says "withdrawn" is passed over, and an answer without notes, such as GitHub's "API rate limit exceeded", gives one sentence with the address. The recipe was run with `just`, `jq` and `glow` of the base, against GitHub and with five made-up answers.
- The makers of Bazzite on System Updater's page about the system are called "Maintainer of Bazzite" however many a new base names; before, one more or less left them all as "Maintainer" (RL-51, E-837, UNIT).
- The unit tests.

A second review of the change found 22 points, some of them twice, and most were repaired: `ujust changelogs` showed only "null", because GitHub's address for the newest version leaves out pre-releases, which TGOS's versions are; the two announcements above were no longer true under TGOS's name; the button about the
previous version promised what it does not do; the changed files did not say that they were changed; the build's notes could not be read on GitHub; and one recipe with the old name was overlooked. What was left on purpose stands below.

## On a whole virtual PC (E-836)

The case `the-system-says-its-own-name` of `lab/edge-cases.py` builds the desktop image from the branch, installs it on a virtual PC and logs in at the login screen. On 2026-12-24 it passed with 8 checks (run 51654020864, commit `ee723c72`, [output](vm/the-system-says-its-own-name.txt)):

- Setup Portal opened by itself, under its new name ([picture](vm/first-login.png)). The lab's account is made without the files that a new account gets, so the case copies the one entry that opens the app. A first run without that entry failed at this check alone (run 51649747710).
- The greeting says "Welcome to TGOS" and names Bazzite's handbook, "which TGOS is built on". `fastfetch` says "TGOS 0.9.0".
- KDE's page: "TGOS 45", "Version 0.9.0, built on Bazzite 45 Desktop Edition" ([picture](vm/about-this-system.png)).
- System Updater shows the news from GitHub's own feed: TGOS 0.1.10, 0.1.9, 0.1.8 and so on ([picture](vm/updater-news.png)).

The first two pictures are cut to the window. A build that is made for such a test does not call itself a pre-release, so the word "pre-release" was not seen there. The NVIDIA image was not started.

## The names of the start menu in texts (E-838, E-839)

TGOS's start menu names the system's programs after what they do ([`packaging/look/names.py`](../../packaging/look/names.py)). Three edge cases came with that (UNIT, 2026-12-24):

- **RL-13:** the menu said "Terminal" while the dashboard, the update notices, the help page and the guide said "Konsole". They say "in Terminal" now, and the help page lists Security, Settings, Terminal and Files beside the old names. A unit test keeps the old word out of the texts.
- **RL-45:** a language with its own name for a program, but without a word from KDE for what the program does, got the English word. It keeps its name now. On the menu entries of the base (45.20261221) this gives back 22 names in five programs: Emoji 8, Passwords 7, Settings 4, Store 2 (`Bazar` in Spanish), Terminal 1. No other name changes. Seven more only spell "Krfb" or "KWalletManager", some in other letters; there the English name of the menu stays.
- **RL-29:** a crash notice took the menu's name, so it said "Files crashed", "Passwords crashed" or "Security crashed". It says "Files (Dolphin) crashed" now, and "TGOS Security crashed" for TGOS's own program. The entry holds the program's own name in `X-TGOS-ProgramName`. Only the image's own entries (`/usr/share/applications`) speak without quotation marks; what a person or an app changed or copied is quoted, as before. `tgos why dolphin` and `tgos why files` both find the crash.

The start menu was not opened with these entries on a virtual PC.

## Limits

- An account that exists already keeps "Bazzite Portal" as the name of its autostart entry (System Settings, Autostart), until the switch "Launch at startup" in the Portal is used. New accounts get the new name.
- The announcement about Fcitx5 comes back once to a person whom it concerns and who had already pressed "Dont show me this again": Bazzite's program remembers an announcement by the checksum of its text, and the text is new.
- System Updater shows `/usr/share/ublue-os/image-info.json` to people as well: Other Utilities, "Display more information" lists it as it is, with Bazzite's name, version and address. Scripts of the base go by the file, so it stays. (Read in the app's code; the page was not opened.)
- "Add System Updater to Steam Big Picture" hands Steam the program, not its menu entry, so Steam should list it as "bazzite-updater" (read in the recipe, not tried in Steam).
- The search looks for the word Bazzite only. "Universal Blue" stays where it names whose work something is, also in the descriptions of the update services ("Universal Blue Update Oneshot Service"): `uupd` is its program, and units of the updates are not changed before 0.9.
- A PC whose name is `bazzite` keeps it. TGOS does not rename a PC.
- KDE writes "TGOS 45" on its page: 45 is Fedora's number, which other programs need in os-release. The line below says TGOS's own number.
- KDE's search shows its texts from a compiled file, where a text can only change to one of the same length. That is why it says "Setup Portal's Actions".
