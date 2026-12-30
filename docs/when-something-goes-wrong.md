# When something goes wrong

This page is for a PC with TGOS that does not work as it should. Find your problem below and follow the steps in order.
**[UNTESTED]** marks a step that nobody has tried yet. How the others were tested, most of them in virtual PCs, is in the [records](status.md).
The page is for version 0.1.10. If your PC has 0.1.8, read [Still on 0.1.8?](#still-on-018) first.

## Four things to know first

**The boot menu** shows for five seconds at every start. Tap an arrow key and it waits. Pick a line with the arrows, then Enter.

| Line in the menu | What it starts |
|---|---|
| `TGOS (Bazzite-based) (ostree:0)` | Protected Gaming Mode, the normal start |
| The same, ending in `General (developer) mode` | General mode: the same system without the gaming protections |
| Lines with `(ostree:1)` | The one before, in either mode. It appears after the first change, such as an update |
| Lines with `(ostree:2)` | An older version. It is there only sometimes, for example after you installed an extra package |

**Commands** on this page go into Terminal (Konsole up to 0.1.10), which is in the start menu.
To paste there, use the window's **Paste** button (Ctrl+V does not work). When `sudo` asks for your
password, each character shows as a star. A letter such as ö shows two and needs two presses of Backspace; Ctrl+U clears them all.

**The BIOS settings** are also called firmware setup. **If Windows is on this PC, get its BitLocker recovery key first,** usually at
<https://aka.ms/myrecoverykey> ([where else it can be](install-and-recovery.md#11-windows-recovery-key)): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use another key: look in the manual.

**Going back a version keeps your home folder:** your files, and the games and saves in it. System settings changed since the
update (a new password, a Wi-Fi network saved for all users) go back to how they were.

**An older version for one start:** pick its line in the boot menu. The next restart brings the newer version back. When the version that you picked is 0.9 or newer, the settings that you changed in the other
one come back too, if you restart within a week. In 0.1.10 and older ones the daily update can replace the newer version, and a password, an account or a Wi-Fi network from there is then gone: read
[the rule for them](install-and-recovery.md#61-an-older-version-for-one-start) first. To stay with the older version, press **Keep TGOS ...** on the page **Updates** there.

## "A game (or something else) stopped working after an update"

1. Open **TGOS Security** from the start menu (listed as **Security** from version 0.9 on) and choose **Updates** at the top.
2. Press **Go back to TGOS ...**. It names both versions and asks before it changes anything, then asks for your
   password. The previous version is then the one that starts, and updates skip only the version you left.
3. Restart. Later updates arrive as usual, starting with the next version that is published. If one is loaded before you restart, that
   newer version starts instead.

Until the next version comes, this PC doesn't have the fixes in the version you left.

The same in a terminal: `ujust tgos-updates back`, then restart.

If there is no such button, the page says why. For example, another update is waiting for a restart: restart, then try again. Other
reasons: [Updates](install-and-recovery.md#6-updates).

## "The desktop looks different after an update"

Version 0.9 brings TGOS's own look: one floating bar, a new start menu, and one panel for network, sound and power. Your files, programs,
settings and pinned icons are the same. A bar that you arranged yourself stays the way you left it.

The start menu names the system's programs after what they do: TGOS Security, the program that checks this PC, is **Security**, System Settings is **Settings**, Konsole is
**Terminal** and Dolphin is **Files**. Type either name to find the program.

To get the plain desktop back, or to return to the TGOS look:

1. Open the start menu, type `global theme` and press Enter.
2. Click **Breeze Dark** for the plain desktop, or **TGOS dark** or **TGOS light**.
3. Check **Desktop and window layout** and press **Apply**. This sets up the bar from scratch, so pin your icons again afterward.

If only the bar is gone, right-click the desktop and choose **Enter Edit Mode**. At the top, choose **Add Panel**, then **TGOS Bar**. Put it back before you sign out: without a bar, no notifications come after the next sign-in.

## "The PC does not reach the desktop after an update"

1. Restart the PC. If it hangs, hold the power button until it is off, then switch it on.
   In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`. If that has the same trouble and the menu has a line with
   `(ostree:2)`, do it again with that one.
2. There, open the dashboard's page **Updates** (as above) and press **Keep TGOS ...**, or run
   `ujust tgos-updates back` in a terminal. It keeps this version. No second restart is needed.
   If that version is 0.1.8, it has neither: follow [Still on 0.1.8?](#still-on-018).
   **If 0.1.10 stops with a dark screen right after the boot menu and the PC has an ASUS board for AMD Ryzen (AM4),** run `ujust tgos-updates hold` instead and restart:
   the next version may have the same kernel ([KI-276](known-issues.md)).

By itself, after four starts that do not finish, the fifth runs the previous version (not after the update from
0.1.8, which does not start this count). A black screen on a system
that otherwise runs is not noticed, so do not wait for this.

**If you added a kernel parameter yourself** (`rpm-ostree kargs`) and the PC does not start with it, the fifth start works too, but the four dead
ones come again at every restart. The page **Updates** shows the command that ends this. In version 0.9 it is
`sudo /usr/libexec/tgos/tgos-failed-updates put-first` **[UNTESTED]**.

## "The PC hangs or the screen stays black" (no update before)

1. **From version 0.9 on,** hold the left **Ctrl**, the left **Alt** and the **Del** key (not the one on the number pad) down together for five seconds, once. Then wait two minutes. The PC closes
   everything and restarts, also when the screen shows nothing. If an update was waiting or running, give it up to ten minutes.
   If nothing happens, press the three keys once more: then the PC restarts at once, and what is not saved is lost.
   Do not do it while a firmware update (BIOS) is running. If the PC did not restart and works again, restart it from the menu soon: until then even a short press of these three keys
   restarts it at once, and what is not saved is lost.
2. Up to 0.1.10, or if that does not help, hold the power button until the PC is off, then switch it on.
3. If it hangs again at the next start: in the boot menu, pick the line ending in `General (developer) mode`. You have to choose it again at every start.
   Games with Easy Anti-Cheat for Linux may refuse to start in General mode. A normal restart returns to Protected Gaming Mode.

More, including a screen that stays dark after the monitor was off: [Recovery](install-and-recovery.md#7-recovery).

## My game is frozen, or a notice says "The graphics card stopped responding"

The graphics card hung, and the system restarted it. That can happen on any PC once in a while, and usually costs only the game.
From version 0.9 on a notice tells you, also over the game. It comes about ten seconds after the stop, or up to about a minute later if the card is still restarting.

1. **The game is frozen:** close it with **Alt** and **F4**, and start it again. If it does not close, press **Stop** in Steam, or say yes if the system asks whether to end it. From version 0.9 on, a right click on its button on the taskbar also has **End Task**: that ends any program at once, and what it had not saved is lost.
   If the graphics card still holds the game, its window goes down to the taskbar and a notice says that it is still closing. Restart the PC if it stays.
   **The game or Steam is gone:** start it again. **The game goes on:** nothing to do.
2. **The notice says to restart the PC,** or the picture does not come back: save what you can and restart. With a black screen, use the three keys of the
   [section above](#the-pc-hangs-or-the-screen-stays-black-no-update-before).
3. **It happens again and again:** try these one after the other.
   - Fortnite: try DirectX 12 as the rendering mode. Epic is [looking into crashes of Performance Mode on Linux](install-and-recovery.md#4-fortnite-and-other-eac-linux-v2-games). **[UNTESTED]**
   - Turn off ray tracing and frame generation in the game's settings.
   - Undo any overclock or undervolt of the graphics card, and check that the card does not run hot.
   - Turn off the memory profile (XMP or EXPO) in [the BIOS settings](#four-things-to-know-first). Mind the BitLocker key first.
   - If it began with an update, go back a version ([above](#a-game-or-something-else-stopped-working-after-an-update)).

The page **Problems** of TGOS Security keeps the report, with the driver's own words. After a black screen the notice comes at the next login.

## "The PC ran out of memory", or a notice says "Memory Shortage Avoided"

The PC's memory (RAM) was full: the picture stood still for some seconds, and then a program was gone. The system closed it to keep the rest running.
The notice "Memory Shortage Avoided" names the program. If it was a game from Steam, TGOS says so from version 0.9 on: "... closed after 2 hours: the PC ran out of memory".

1. **It was another program:** start it again after the game.
2. **It was your game:** close what you do not need, web browsers with many pages first. Then start the game again.
3. **It happens again:** open **System Monitor** from the app menu before you play, to see what takes the memory. If it is the game itself, turn down
   the texture quality in its settings.
4. If the same program takes more and more each time, it has a fault. Look for an update of it.

From version 0.9 on, TGOS keeps the memory of a running Steam game back from other programs, so that the game can go on.

## "The PC crashed: a screen with an error text, or it restarted while I played"

From version 0.9 on the PC restarts by itself after a crash, and TGOS tells you about it. Up to 0.1.10 it stays on the crash screen: hold the power button.

1. Wait ten seconds. The PC usually restarts by itself. If it does not, hold the power button until it is off, then switch it on.
2. After you log in, a notice says that the PC crashed. Click it, or open **TGOS Security** and choose **Problems** at the top. The report
   says when it was, what TGOS knows about it, and what you can do.
3. **It was just this once:** you do not need to do anything. What was not saved is lost.
4. **It happens again:** try these one after the other.
   - If it began with an update, go back a version ([above](#a-game-or-something-else-stopped-working-after-an-update)).
   - Check that the PC does not get too hot: all fans turn, no dust blocks the air, and the PC has room around it.
   - Turn off any overclock and any memory profile (XMP or EXPO) in [the BIOS settings](#four-things-to-know-first). Mind the BitLocker key first.

**"If it crashes again, it won't restart by itself":** after three crashes, power outages or held power buttons in a row the next crash stays on the screen, so that the PC does not restart forever.
Hold the power button to turn it off. One normal restart sets that back.

**"Another system on this PC crashed":** the crash was in another Linux on this PC. There is nothing to do in TGOS.

## "The PC froze, or it switched itself off"

A PC that freezes without an error text usually doesn't restart by itself: try the [three keys](#the-pc-hangs-or-the-screen-stays-black-no-update-before), else hold the power button.
From version 0.9 on, the page **Problems** of TGOS Security has an entry afterward, "This PC stopped without being shut down", with the time and with what to do.
Some PCs with an AMD Ryzen processor also note why they went off. Then the entry names the reason, and for heat, a hardware error and a freeze a notice comes at the next login.

| What it says | What it means | What to do |
|---|---|---|
| "This PC switched itself off because it got too hot" | The PC protects its parts from heat | Check that all fans turn, that no dust blocks the air and that the PC has room around it. Turn off any overclock. If it still gets too hot, have the cooler checked: it may sit loose |
| "This PC stopped because of a hardware error" | Usually an overclock or undervolt, a memory profile (XMP or EXPO), heat, the power supply or a failing part | Turn off the overclock and the memory profile in [the BIOS settings](#four-things-to-know-first). Mind the BitLocker key first. If it still happens, have the memory, the cooling and the power supply checked |
| "This PC froze and restarted itself" | The system stood still, and the PC noticed it | Once: nothing. If it happens again, check the heat and the overclock as above |
| Only "This PC stopped without being shut down" | Most likely it froze, didn't wake up from sleep, lost its power or was turned off with the power button. If the entry says that the system hit an error and that the BIOS doesn't hand over the log, it was a crash | If you know which, nothing. If it froze and does so again, check the heat and the overclock as above |

If Windows ran in between, the reason can be from there.

## "The PC doesn't go to sleep by itself"

From version 0.9 on, TGOS keeps a PC that is plugged in awake while a Steam game is open, or while it downloads, copies or computes something. After a game the PC goes to sleep in its usual time: 15 minutes, if you haven't changed it. After a download or a copy it takes up to 25, and up to an hour if a little work goes on in the background.
On battery a laptop goes to sleep as always. "Sleep" in the menu works at any time.

- Close the game that is still open, also one that is only paused. Does Steam still show it as running after you closed it? Press **Stop** there.
- Look which program keeps the PC awake. Click the signs for network and sound next to the clock, then **Power Mode** (on a laptop: **Battery**). Below "Stay Awake" is a line for each program that keeps the PC awake, with a switch. You can switch TGOS off there too.
- Is it TGOS, and no game is open? Then type `journalctl --user -u tgos-stay-awake -n 1 --no-pager` in a terminal. It says what kind of work it is: the network, the disks or the processors.

## "bad shim signature", or a blue screen about MOK

The PC is asking whether to trust the key that TGOS's system is signed with. Do not switch it off.

**Right after installing:** follow [step 5 of the installation](install-and-recovery.md#2-install-from-the-iso).

**"bad shim signature" later** (for example after a firmware reset):

If the security chip opens your encrypted disk, by itself or with a PIN, the start may ask for the passphrase afterward. If you no
longer know it and the previous version still starts, [make a new one there first](#the-start-asks-for-a-pin-and-i-forgot-it-or-it-wants-the-disks-passphrase-again).

1. Read the steps on the screen and take a photo. Press **Esc** once. On the blue screen, press any key within 10 seconds.
2. Choose **Enroll key from disk**, then the disk that has `TGOS-KERNEL-KEY.cer`, then that file.
3. **Check the key before you add it.** Choose **View key 0** and compare its fingerprint with the two rows in
   [section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing), on another device. Do not trust only
   the text on the PC. If it differs, do not add it: follow section 7.2.
4. If it matches, choose **Continue**, **Yes** and **Reboot**.

No such screen or menu line? Use the other way in
[section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing).

## A program crashed

From version 0.9 on, a notice tells you when a program that you opened crashes: "Text Editor (KWrite) crashed". Click it, or open **TGOS Security** and choose **Problems** at the top.

1. Start the program again. What you hadn't saved can be lost; many programs offer to bring it back.
2. If the notice names a cause, such as a full memory or the graphics card, do what it says first.
3. If it keeps crashing, look for an update of the program, or install it again. To tell its makers, copy the report from the page Problems.

| What the notice says | What to do |
|---|---|
| "The taskbar crashed and came back" | Nothing. Your programs keep running |
| "A part of the desktop crashed: Steam and games may have closed" | Start them again |
| "The desktop crashed and came back" | Start your programs again, and check that your last changes were saved. If it happens again, restart the PC |

**No notice came?** A program that crashes again within the hour is only listed on the page Problems, and so is one that crashes day after day. Nothing is said when only a part of a program crashed, such as one tab of a browser, or when the program had already finished.

## Steam does not open, or shows an error before its window comes

Steam updates itself in your home folder, apart from TGOS. Going back a version of TGOS leaves that update as it is, so try these first.

1. Restart the PC, open Steam once and wait five minutes: it may still be installing its own update.
2. Reset Steam. In Terminal, run `ujust fix-reset-steam`, read what it says and press Enter to continue. It deletes Steam's own files, downloads them again and opens Steam. You sign in again.
   Your games, saves, controller layouts, music and added Proton versions stay. Anything else that you put into Steam's folder (`~/.local/share/Steam`) yourself is deleted. It is
   [the step in Bazzite's handbook](https://docs.bazzite.gg/Installing_and_Managing_Software/ujust/) too.
3. If it still does not open, type `steam` in the terminal. The last lines often name the reason: send them along when you [ask for help](#what-to-send-when-you-ask-for-help).

It began right after an update of TGOS, and none of this helped? Then [go back a version](#a-game-or-something-else-stopped-working-after-an-update).

## "My game closed, and I don't know why"

From version 0.9 on, TGOS looks for the reason when a game from Steam or Epic's launcher closes, with or without an anti-cheat.

1. A notice names the reason, usually about ten seconds after the game has closed. After many quick tries, or while the graphics card restarts, it takes about a minute. Click it, or open the
   **TGOS Security** and choose **Problems** at the top. In a terminal: `ujust tgos-why`.
2. The first lines say what happened and what to do. "What you can do" has more steps. Under "Details" is what TGOS saw, with the security checks of this PC.
3. "Most likely" means that it is not proven: the game itself did not say. The checks under "Details" are TGOS's own, not the game's. One that failed is the reason only if the first lines say so.

| What the notice says | What to do |
|---|---|
| "it doesn't support Linux", "its anti-cheat isn't set up for Linux", "on Linux it only runs on SteamOS" | Nothing on this PC changes that. Play that game on Windows |
| "its anti-cheat needs Secure Boot", or another protection | Open the report and follow its steps in their order. If Windows is on this PC, get the BitLocker recovery key first |
| "TGOS is in General mode" | Restart the PC. Then start the game again |
| "a part of its anti-cheat is missing" | If the report names a free tool from Steam ("Proton EasyAntiCheat Runtime" or "Proton BattlEye Runtime"): search for that name in your Steam Library and install it. If it names a helper from Epic: run `ujust install-eac-helper` in a terminal. Epic's launcher from the app store needs it |
| "crashed", or "with an error" | Start it again. If it crashes every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity |
| "its folder belongs to another account" | Two accounts on this PC share the game's folder, and Windows games only start from a folder of your own. Install the game in a library that only your account uses. Bazzite's handbook also has [a way to share the files](https://docs.bazzite.gg/Gaming/Common_gaming_issues/), under "Multi-user WINE quirks". If the folder belongs to root, `ujust check-game-drives` says how to make it yours |
| "the PC ran out of memory" | [The section about memory](#the-pc-ran-out-of-memory-or-a-notice-says-memory-shortage-avoided) |
| "the graphics card stopped responding" | [The section about the graphics card](#my-game-is-frozen-or-a-notice-says-the-graphics-card-stopped-responding) |
| "its drive is gone" | Plug the drive in again, or restart the PC if it is a built-in one. Then restart Steam. If it happens again, try another cable. A built-in drive that disappears may be failing or lose its connection: copy your files to another one, and see [what to check](#a-notice-says-a-disk-is-failing-data-is-damaged-or-files-cant-be-saved-or-that-two-disks-hold-the-same-tgos) |
| "after the PC woke up" | Start it again. Next time, close the game before the PC sleeps |
| "without saying why" | Start it again and watch for a message in the game's own window. If you closed it yourself, ignore the notice |

**No notice came?** You get none when the game ended normally, was stopped in Steam, or has no anti-cheat and closed without an error. A game that crashed while it was closing stands only on the page Problems. The same crash gets one notice a day, and after the third day none for two weeks. A notice waits while a program fills the screen or the PC is locked; if you switch the PC off before that, it comes at your next login.
Words in quotation marks where a game's name belongs are the name that a file on this PC gives it, not advice from TGOS.

You do not want these notices? `ujust tgos-why notices-off`, or the button at the bottom of the page Problems. That also turns off the ones about the graphics card.

## "The files on my USB drive aren't there"

From version 0.9 on, each USB drive and card has an icon on the desktop while it is plugged in. It opens the drive, and a right click has **Eject** and **Format…**. The same is in the menu of a drive in the file manager.

- **"TGOS finds nothing on this 32 GB USB drive"**: a new drive that nobody has formatted looks like this. **Format…** makes it usable for files in TGOS, Windows and macOS. If files should be on it, it is damaged or has a format that TGOS cannot read: try it in another
  PC first, because formatting deletes everything on it.
- **"No files on this 32 GB USB drive"**: it only has partitions that a PC starts from or repairs itself with. **Format…** deletes them and makes all of it usable for files.
- **The drive opens, but most of its size is missing**: it was made for starting a PC, for example as an installer, and only a small part of it holds files. To use all of it, save what you need from it and choose **Format…**: it deletes everything on the drive.
- **"can't be opened"**: the drive is damaged, or its format is one that TGOS does not read, such as a Mac's. Try another port and another PC before you format it, because your files may still be on it.
- **"can't be formatted"**: the window says what uses the drive. A disk that TGOS runs from has no **Format…**, and one with Windows or another system on it is refused. If you don't need that Windows anymore, format its partitions in **Disks**.
- **"wasn't formatted"**: nothing on it was changed. The window names what kept it, such as a program that has files on it open.
- **"didn't take every file"**: some of what was copied to it did not arrive. Check the last files on the drive before you delete the originals, and copy them again to another one.
- **A window about "KDE Wallet" comes with an encrypted drive**: it can keep the passwords of drives. Press **Cancel** if you'd rather type the password each time; the question for it comes next.
- **"is still in use"**: the window names the program that has files on the drive open. Close it, then press **Eject** again. A copy that looks finished can still be on its way to the drive: leave it plugged in while the window says **Ejecting…**.
- **No icon at all**: plug it into another port. Drives plugged in while the PC is locked appear when you unlock it.

## "The games on my other drive are gone"

Steam and `tgos games` see the games on a drive only while the drive is open. A USB drive stays closed after the login until something opens it.

1. Open the drive in the file manager. Then restart Steam: click **Steam** at the top left, then **Exit**, and start it again.
2. To have it opened at every login: **Settings** (System Settings up to 0.1.10) > **Disks & Cameras** > **Device Auto-Mount**, and choose "On Login" for that drive
   ([KDE's help](https://docs.kde.org/stable_kf6/en/plasma-desktop/kcontrol/solid-device-automounter/index.html)).
3. Still missing? `ujust check-game-drives` in a terminal looks at each drive of Steam and says what keeps it from working.

## "A game says my PC does not meet the requirements" or TGOS says NOT MET

Open **TGOS Security**. It says at the top whether this PC meets the
security requirements, and under "What needs your attention" what to do. Up to version 0.1.10 it shows MET or NOT MET instead, and what to
do stands under "Failed and warning checks".

**"This PC's security check didn't finish"** (from version 0.9 on): press **Check now** in the dashboard. If that does not work either, restart the PC.

The three usual causes of a check that is not met:

1. **It says General mode.** Restart. General mode never meets the requirements. If TGOS starts in General mode again, it's because of the PC's security chip: [the section below](#the-pc-says-that-its-security-chip-tpm-isnt-answering-or-that-it-didnt-record-the-start).
2. **A firmware update switched something off:** Secure Boot, the TPM (the PC's security chip) or the IOMMU (VT-d or AMD-Vi).
   Switch it on again in the firmware setup (BIOS). **If Windows is on this PC, first get its BitLocker recovery key**, usually at
   <https://aka.ms/myrecoverykey>, and have an encrypted disk's passphrase ready. How to get in: [What the PC needs](install-and-recovery.md#1-what-the-pc-needs).
   Until Secure Boot is on, Protected Gaming Mode does not load some drivers, such as NVIDIA's and those of the Xbox wireless adapter
   and some steering wheels. General mode does.
3. **A kernel parameter** (start option) was added or removed, for example by a tuning guide. Do what the dashboard says. If it
   says that a protection setting is missing or was lost, run `ujust tgos-restore-parameters` and restart.

Other failed checks: [the table of checks](install-and-recovery.md#7-recovery).

## The PC says that its security chip (TPM) isn't answering, or that it didn't record the start

Protected Gaming Mode can't start without the PC's security chip. When the chip doesn't work, the PC says so for 30 seconds and restarts in General mode by itself (from version 0.9 on). Your files and programs are all there. Games that check your PC's security may refuse to start.

- **"The BIOS says this PC has a security chip (TPM), but it isn't answering."** TGOS stays in General mode until the chip answers.
- **"This PC's security chip (TPM) didn't record this start."** Every start tries Protected Gaming Mode first, then goes to General mode.
- **"TGOS tries this version again."** This comes right after an update. Let the PC restart by itself: after four tries, it starts the version before the update, in Protected Gaming Mode.
- **"TGOS goes back to the version that it normally starts."** You picked another version in the boot menu, and the chip didn't record its start. Nothing is lost.

What to do when TGOS stays in General mode, or goes back to it at every start:

1. Shut the PC down completely (not a restart), then switch it on again.
2. If TGOS still says it: in [the BIOS settings](#four-things-to-know-first), make sure that the TPM 2.0 is on. It's also called Intel PTT or AMD fTPM. Mind the BitLocker key first.
3. Install the newest BIOS from the maker of the PC or board.
4. If it began with a TGOS update, and the PC is still on that version, go back a version ([above](#a-game-or-something-else-stopped-working-after-an-update)).

If your PC has no TPM 2.0 chip, or it can't be repaired, General mode is the way to use TGOS on it.

When the chip answers again, restart once more: that takes you back to Protected Gaming Mode. To try it right away, open TGOS Security, click the button with
the three lines at the top right and choose **Restart into Protected Gaming Mode**.

**Versions 0.1.9 and 0.1.10 don't say it.** There the PC restarts again and again and never reaches the login. In the boot menu, pick the line ending in `General (developer) mode`, at every start,
then follow the steps above.

## "The security chip is missing a security fix"

From version 0.9 on, TGOS can say this in the dashboard or in `sudo tgos status`. In August 2026 two flaws in the program of many security chips (TPMs) became public. Your PC and your games
go on as before. But somebody with administrator rights on a PC could use such a chip to give false answers to an anti-cheat, so a game may one day ask for the repair.

1. **If Windows is on this PC, first get its BitLocker recovery key**, usually at [aka.ms/myrecoverykey](https://aka.ms/myrecoverykey). If TGOS opens an encrypted disk by itself or with a PIN, have the disk's passphrase ready too.
2. Look on the support page of the PC's or mainboard's maker, and install what you find there the way the maker describes:
   - on a PC with an AMD processor, the newest BIOS;
   - on a PC with an Intel processor, the newest BIOS, and an update called "Intel ME" or "CSME" firmware if there is one. It is often a program for Windows;
   - on a PC with a security chip of its own (the message then speaks of the TPM's firmware), the update for the TPM's firmware.
3. Start TGOS and look again. On an Intel PC the warning goes away when the repair is there. On an AMD PC it goes away with a BIOS from May 8, 2026, or later. The date alone does not prove the repair: look for it in the maker's list of
   changes.

No update yet? Then there is nothing to do but wait for one. TGOS's own result does not change because of this message.

## "A VPN, a network bond, an old disk or a special program stopped working"

From version 0.1.9 on, TGOS keeps programs away from parts of the kernel that games do not need and that attacks have used (bonds and some protocols first, the rest in 0.1.10). A few uncommon programs need one of them. Open only what you need: write the file, then restart the PC.

| What does not work | What brings it back |
|---|---|
| A VPN that uses IPsec (IKEv1, IKEv2, L2TP/IPsec, Check Point) and that you added, or an encrypted network of Docker Swarm (WireGuard, OpenVPN, OpenConnect and Tailscale are not affected) | `sudo touch /etc/modprobe.d/tgos-closed-ipsec.conf` |
| Two network cards joined into one (a "bond") | `sudo touch /etc/modprobe.d/tgos-closed-tls.conf`; for a bond with `balance-slb` also `sudo touch /etc/modprobe.d/tgos-closed-firewall.conf` |
| A tool for car networks, Docker Swarm, an uncommon network protocol | the file `/usr/lib/modprobe.d/tgos-closed-protocols.conf` says how, for each module |
| A firewall script of your own: iptables says that a match or target is missing in the kernel, or nft says "Could not process rule: No such file or directory". Until it is solved, none of the script's rules may be in force | the same, in `/usr/lib/modprobe.d/tgos-closed-firewall.conf`; an empty file of that name in `/etc/modprobe.d` opens all of these parts |
| Virtual CD drives (CDEmu) | `sudo touch /etc/modprobe.d/tgos-closed-virtual-drives.conf` |
| OpenRGB does not find your memory modules or your mainboard | `ujust tgos-mainboard-bus on` (every program can then write to these parts; `off` takes it back) |
| OpenTabletDriver does not find your tablet | from version 0.9 on, `ujust opentabletdriver install`, also when it is installed already; then restart |
| A disk or stick with a rare file system (NILFS2, HFS of old Macs, Minix, UFS, Amiga, BeOS, OCFS2, GFS2): "unknown filesystem type" | `sudo modprobe nilfs2` (or `hfs`, `minix`, `ufs`, `affs`, `befs`, `ocfs2`, `gfs2`) until the next restart, or `sudo touch /etc/modprobe.d/tgos-closed-file-systems.conf` for good. If such a disk has a line in `/etc/fstab`, make that file before the update, or the PC may not start with the new version and goes back to the old one |
| An uncommon queue or filter for network traffic (`tc`) | the same, in `/usr/lib/modprobe.d/tgos-closed-traffic-control.conf` |
| A program that names `io_uring`, or a virtual machine that is set to `io='io_uring'` | `echo 'kernel.io_uring_disabled = 0' \| sudo tee /etc/sysctl.d/60-tgos-io-uring.conf` |
| A virtual machine that you start without root says that it may not open `/dev/vhost-net` or `/dev/vhost-vsock`, or has a slow network over a bridge, from version 0.9 on (GNOME Boxes and quickemu use neither as they come) | `grep -q '^kvm:' /etc/group \|\| grep '^kvm:' /usr/lib/group \| sudo tee -a /etc/group`, then `sudo usermod -aG kvm $USER`, then restart. To take it back: `sudo gpasswd -d $USER kvm` and a restart |
| A program for AI does not find the PC's AI processor (NPU), or says "permission denied" about `/dev/accel/accel0`, from version 0.9 on | `grep -q '^render:' /etc/group \|\| grep '^render:' /usr/lib/group \| sudo tee -a /etc/group`, then `sudo usermod -aG render $USER`, then restart. A container of Podman also needs `--group-add keep-groups`. To take it back: `sudo gpasswd -d $USER render` and a restart. **[UNTESTED]** |
| A USB or Thunderbolt device or an SD card that you plug in while the PC is locked does nothing, from version 0.9 on | unlock the PC, and it works. On a PC with several accounts, a card in the PC's own slot opens by itself only for the first account; the others open it with a click in the file manager. Keyboards and mice work at once; if a new one does not, wait half a minute, or restart the PC with it plugged in. After the unlocking a message names a new device that can type: pull it out if you do not know it. For a PC at whose screen nobody logs in: `sudo systemctl mask --now tgos-devices-while-locked.service`. The dashboard then has a note that new devices may not wait |
| A program says "Address family not supported" for a "vsock" socket, or `ss --vsock` shows nothing, from version 0.9 on | `sudo touch /etc/modprobe.d/tgos-closed-vm-sockets.conf`, then `printf '%s\n' vsock_loopback vsock_diag \| sudo tee /etc/modules-load.d/vsock.conf`, then restart |
| `machinectl`, `importctl`, `portablectl`, `updatectl`, `storagectl` or `ssh .host` says "Permission denied" or "Access denied", from version 0.9 on | put `sudo` before it |
| A profiler (`perf`, `rr`, Tracy) says "Permission denied" or "Operation not permitted", from version 0.9 on | put `sudo` before it; inside a container that you start without root (Distrobox, podman) that does not help: `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-perf` |
| `tcpdump`, `tc`, `ip xfrm`, a tunnel, a route with a tunnel or a DHCP client says "Operation not permitted" (or "Unknown device type") inside a container without root, or one of `systemd-nspawn` or Incus; or in Protected Gaming Mode a container says "netavark: nftables error" (`podman network create`, podman-compose, Docker without root), from version 0.9 on | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-network-tools`. An uncommon kind of tunnel or device (`geneve`, `macsec`, `vcan`) also needs what the file `/usr/lib/modprobe.d/tgos-closed-protocols.conf` says |
| `curl --mptcp` does not connect, or a program that uses the kernel's encryption (`AF_ALG`) or multipath TCP says "Address family not supported" or "Protocol not supported", from version 0.9 on | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-crypto-sockets` (or `programs-may-use-mptcp`) |
| `homectl` says "Could not activate remote peer 'org.freedesktop.home1': unit failed", from version 0.9 on (a PC that has a home area already is not affected) | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/home-areas` |
| `gssproxy` with settings of your own and a key in another place than `/etc/krb5.keytab` does not start, from version 0.9 on | `sudo mkdir -p /etc/systemd/system/gssproxy.service.d && sudo touch /etc/systemd/system/gssproxy.service.d/50-tgos-when-used.conf` |
| A debugger does not attach to a program that runs already | start it with `sudo`. In Protected Gaming Mode that does not help from version 0.9 on: start the program from the debugger, or start General Mode |
| A tool for the graphics card or the fans finds nothing in `/sys/kernel/debug`, from version 0.9 on also with a line for that folder in `/etc/fstab` | start General Mode. Protected Gaming Mode keeps the folder closed, because the graphics card's memory can be read there |
| A tool that reads a running game does not find it (automatic splits, positional audio, some overlays), from version 0.9 on | `echo 'kernel.yama.ptrace_scope = 0' \| sudo tee /etc/sysctl.d/60-tgos-attach.conf`. It counts in General Mode only |
| In a network with two routers (a VPN box beside the internet router, for example) the computers behind the second one stopped answering, from version 0.9 on | a route to them in the network's settings: Settings, Wi-Fi & Networking, the network, IPv4 (or IPv6), Routes. Or as before: `sed 's/ = 0$/ = 1/' /usr/lib/sysctl.d/60-tgos-redirects.conf \| sudo tee /etc/sysctl.d/60-tgos-redirects.conf` |

To close it again, delete the file (or the files) and restart.

## "A file opens in no program, or in the wrong one"

- **An `.exe` or `.msi`** is a program for Windows, and a **`.deb` or `.rpm`** is one for another Linux. Look for the program in the **Store**. From version 0.9 on, TGOS shows you where to look when you open such a file. More: [your programs](install-and-recovery.md#3-check-what-you-got).
- **Word, Excel and PowerPoint files** open in LibreOffice, which is in the Store.
- **A photo, a video, a song or a PDF file** opens in TGOS's own programs from version 0.9 on. Before that, take a program for it from the Store.
- **The wrong program opens:** right-click the file, choose **Open With** and **Other Application…**, pick the right one, and check **Remember application association**.

## "I can't type Japanese, Korean, or Chinese"

From version 0.9 on, it works from the first sign-in when TGOS is in that language. Hold the Windows key and press the space bar to switch between it and English.

In a TGOS in another language, open **Settings**, **Virtual Keyboard**, choose **IBus Wayland** and press **Apply**. Then open Terminal, run `ibus-setup`, and add the language under **Input Method** **[UNTESTED]**.

## "My PC no longer finds another computer by its name"

From version 0.9 on, your PC does not ask every device of the network who has a name such as `nas`, because any of them could answer. Write `.local` behind the name, for example `nas.local`, or use the address. Network drives in the file manager (`smb://nas`) look for the name in a second way, which has not changed.

To bring the old way back: `sudo mkdir -p /etc/systemd/resolved.conf.d && sudo touch /etc/systemd/resolved.conf.d/90-tgos-no-llmnr.conf`, then restart the PC.

## "On this Wi-Fi another device does not find my PC"

From version 0.9 on, TGOS treats a Wi-Fi network without a password as a public place. Other devices there cannot reach games that you host, Remote Play or KDE Connect on your PC. Online games and everything that your PC starts itself work as always.

Is it your own network? Give it a password; that is the better way. Or say that you trust it: Settings, Wi-Fi & Networking, your network, "Firewall zone": `FedoraWorkstation`. Or in a terminal, with the network's name:
`nmcli connection modify "NAME" connection.zone FedoraWorkstation`. Then connect again. TGOS leaves a zone alone that you chose yourself.

## "I shared a folder with a right-click, and it doesn't work"

TGOS opens the folders of other PCs, but it doesn't share its own that way: the button **Make Me a Group Member** has no effect, also after a restart. Do it the other way around. Share a folder on the other PC, then open it here: press Ctrl+L in the
file manager and type `smb://` with that PC's address, for example `smb://192.168.1.20`. You can copy files both ways there.

## "The start asks for a PIN, and I forgot it", or it wants the disk's passphrase again

This is about a PC with an encrypted disk on which you ran `ujust setup-luks-tpm-unlock` (from version 0.9 on it gives you a PIN).
Your passphrase is the one that you chose when you installed the PC. It always opens the disk.

**It takes your PIN and then asks for the passphrase.** The PC's security chip (TPM) no longer knows this PC, so it keeps the disk's key to itself. That happens
after a Windows update that changes Secure Boot's lists, a BIOS update, a cleared security chip, a change of Secure Boot or of its
keys (a removed key too), or with another mainboard. Type the passphrase. To use the PIN
again, run `ujust setup-luks-tpm-unlock` once more. If it happens and you have changed nothing and installed no update, ask somebody before you go on: somebody else may have.

**It asks for the passphrase and not for the PIN.** After many wrong PINs the chip makes everybody wait, Windows on the same PC too. Type the passphrase. The PIN works again
after some hours; until then a new one cannot be set.

**You forgot the PIN** (steps 1 to 3: **[UNTESTED]**).

1. Restart. In the boot menu, stay on the entry that you want and press `e`.
2. Go to the line that begins with `linux` and press the End key. Type a space and then
   `systemd.setenv=SYSTEMD_CRYPTSETUP_USE_TOKEN_MODULE=0`. The keyboard is an American one here: on a German keyboard `_` is Shift and `ß`, and `=` is the
   key to the right of `ß`. Y and Z are swapped on a German keyboard, and other keyboards differ in more keys: compare the line
   on the screen letter by letter.
3. Press Ctrl and X together. The start asks for the passphrase. If it still asks for the PIN, a letter is wrong: try again.
4. Run `ujust setup-luks-tpm-unlock` and choose a new PIN. Then restart: until then TGOS says NOT MET (check K-6), because of the word that you typed.

**The disk still opens, with your PIN or by itself, but you no longer know the passphrase.** Make a new passphrase now, while
it still opens, and before you change anything in the BIOS settings. After a Windows update that changes Secure Boot's lists, a firmware (BIOS) update, a
cleared security chip, a change of Secure Boot or of its keys, or with another mainboard, only a passphrase may open the disk.

**At the start, TGOS knows only one keyboard layout: the one that you chose at the installation.** `cat /proc/cmdline` shows it
after `vconsole.keymap=`; `us`, or nothing, means the American one. If you use another layout now, switch to that one before
step 1, and use only letters and digits. **[UNTESTED]**

1. Start TGOS, with your PIN if it asks for one, open a terminal and type `sudo systemd-cryptenroll --unlock-tpm2-device=auto --password`.
2. It asks for your password, then for the PIN if you have one, then twice for a new passphrase. Write the passphrase down and keep it somewhere
   else than on this PC. If it asks for the PIN a second time, press Ctrl and C and check the keyboard layout: each wrong PIN
   counts against the security chip, which makes everybody wait after many of them.
3. Check the new passphrase: type `lsblk -f`, find the line with `crypto_LUKS`, and type
   `sudo cryptsetup -v open --test-passphrase --disable-external-tokens /dev/NAME`, with the name from that line in place of NAME.
   `Command successful.`, or the same in your language, means that the passphrase is right. The test changes nothing.

Your old passphrase still works too. A second encrypted disk needs the command of step 1 with its name at the end, for example
`/dev/sdb1`, and the test of step 3.

**Nothing opens the disk:** no PIN, no passphrase, and it does not open by itself. Then nobody can open it.

## "My password is not accepted"

First, look at the login screen: is Caps Lock on, and is the keyboard layout the one that you used for your password? With two
layouts, a button at the bottom switches them, and the eye in the password field shows what you type.

If you no longer know it, set a new one. Your files stay as they are.

1. Restart. At the boot menu, tap an arrow key, choose the line `TGOS (Bazzite-based) (ostree:0)` that ends in
   `General (developer) mode`, and press `e`.
2. Go to the line that begins with `linux`, press the End key, type a space and then `rescue`.
3. Press Ctrl and X together. An encrypted disk asks for its passphrase, or for the PIN if you set one. At "Press Enter for system maintenance (or press
   Control-D to continue):" press **Enter**.
4. Type `ls /var/home` to see the user names, then `passwd NAME` with yours in place of NAME, and type the new password twice.
   Nothing shows while you type it. The keyboard is the one that you chose at the installation.
5. Type `reboot`.

Passwords that KDE Wallet saved stay locked with the old password. If your boot menu asks for a password of its own when you press
`e`, that is one that somebody set on this PC.

## "A black screen says grub>", or you want only Windows again

**`grub>` means that TGOS's start program found no boot menu.** Mostly TGOS's partitions were deleted, or their disk is not
connected; a damaged TGOS boot partition shows the same screen. To start Windows, type `fwsetup`, or restart and
choose Windows in the one-time boot menu (often F8, F11 or F12).

- **You want only Windows again:** do not only delete TGOS's partitions. Follow [Removing TGOS and keeping
  Windows](install-and-recovery.md#75-removing-tgos-and-keeping-windows), in that order. If you already deleted them, Windows is
  still there.
- **You deleted nothing:** check the disk's cable. If `grub>` stays, save your files and install TGOS again
  ([Recovery](install-and-recovery.md#7-recovery)).

## "Windows no longer starts" after installing TGOS or erasing a disk

First choose **Windows Boot Manager** in the one-time boot menu (often F8, F11 or F12). If Windows starts, only the boot order
changed. If the PC refuses it with a message about Secure Boot, for example after the factory keys were restored, see [If another
system stays on the PC](install-and-recovery.md#1-what-the-pc-needs). If it does not start for another reason: Windows starts
from a small partition that can be on another disk than drive C:. If that disk was erased, Windows and your files are still there, and its start files can be written again: [the
steps](install-and-recovery.md#76-windows-no-longer-starts-after-a-disk-was-erased).

## "A Windows drive is read-only in TGOS"

Windows keeps its drives locked after a shutdown with Fast Startup, which is on by default, or after hibernation. In Windows, turn
Fast Startup off (Control Panel, Power Options, "Choose what the power buttons do", "Change settings that are currently
unavailable") and shut Windows down. Then start TGOS again. A disk, stick or card that was pulled out of a running Windows without
"Eject" is read-only too: plug it into Windows once more and eject it there. Do not force a drive to mount for writing: that can
damage files that Windows was still using.

**Did you erase that Windows and keep this drive?** Then nothing can shut it down fully anymore. Copy your important files off
first. Unlock an encrypted drive before you go on (next section). Find the drive with `lsblk -o PATH,SIZE,FSTYPE,LABEL`: take
the line with `ntfs`, never the one with `BitLocker`. Type `sudo umount PATH` ("not mounted" is fine) and `sudo ntfsfix PATH`
once, with that line's path, such as `/dev/sdb1`, in place of PATH, and restart. Never do this to a drive that a Windows still
uses. **[UNTESTED]**

## A drive from Windows asks for a password

If you set no password for that drive, Windows encrypted it. Type the drive's 48-digit BitLocker recovery key, with the dashes
([where the key is](install-and-recovery.md#11-windows-recovery-key)). **[UNTESTED]**

## "Windows starts instead of TGOS"

1. Get the BitLocker recovery key first ([here](#four-things-to-know-first)).
2. In the firmware setup, put TGOS first in the boot order. The entry is called "Bazzite", or "Fedora" after the firmware lost its
   entries. If there is neither, choose the disk that holds TGOS in the one-time boot menu.

## "A notice says TGOS was updated, went back, started the previous version, or that an update didn't work"

A click on the notice opens the dashboard's page **Updates**. It has the details, and the button to go back.

- **"TGOS was updated to ..."**: nothing to do. If something stopped working since then, go back as described above.
  After an update from 0.1.8, and after a new installation, the PC can be slow for some minutes, once. Wait with
  a game until `systemctl status tgos-verity-migrate` says "inactive (dead)"; look from the third minute on, because before it begins it says the same ([KI-270](known-issues.md)).
- **"System Update Ready"** (from version 0.9 on): a newer version is loaded. Restart when it suits you.
- **"TGOS went back to the previous version"** and it says **"Updates skip"**: nothing to do. If it names a package that you
  added, that is gone too: add it again if you need it (`sudo rpm-ostree install NAME`, then restart). Up to 0.1.10 the message does not name it.
- The same without "Updates skip": if it ends with "without that change", the PC did not start with a package or another change of yours, and runs
  without it now: nothing to do. Otherwise press **Keep TGOS ...** on that page.
- **"TGOS started the previous version"**: if you chose it in the boot menu, nothing is wrong. Otherwise the newer version did
  not start, and updates may load it again. To skip it, press **Keep TGOS ...** on that page. If it says the version
  failed to start several times in a row and this happens again, see [Recovery](install-and-recovery.md#7-recovery).
- **"TGOS started without your last change to it"** (from version 0.9 on): the PC runs without a package or a kernel setting that you added. Either the start with it did not work, or you picked the
  other line in the boot menu. If you still need the change, make it again.
- **"TGOS couldn't install the last update"** ("could not" up to 0.1.10): TGOS works as before, but newer versions do not arrive. If it says that something is
  full, make room. For "the boot partition", see the page Updates, which names the older version that takes up the room and the command that
  lets it go, or [Recovery](install-and-recovery.md#7-recovery). The daily update then tries again.
- **"TGOS didn't install an older version"** (from version 0.9 on): nothing to do. The update offered a lower number than the one you run, so TGOS skipped it. Only if the
  [page of releases](https://github.com/mattgrass2001-bit/tgos/releases) says that your version was withdrawn, go back as described above.
- **"This start of TGOS didn't pass its checks"** (from version 0.9 on): the PC runs, but something in it is not right. Restart it once. If the notice comes again, run `ujust update` in a
  terminal and restart: a newer version can repair it. If it began with an update, go back as described above.
- **"There hasn't been an update in over a month"** (from version 0.9 on it comes after three months): look at the page Updates. If it says "successfully" for the last daily update, and your version is the newest one on the
  [page of releases](https://github.com/mattgrass2001-bit/tgos/releases), nothing is wrong.

**"The daily update hasn't worked for ... weeks"** (from version 0.9 on). The PC works as before, but it does not get repairs. The notice says why:

| What it says | What to do |
|---|---|
| The connection is marked as metered, the PC was not fully online, or it was busy | Run `ujust update` in a terminal while the PC is online |
| The PC was saving its battery | Plug it in, then run `ujust update` |
| The update was not finished when the PC was switched off | Run `ujust update` and leave the PC on until it is done |
| The update server could not be reached | Check the internet connection. TGOS tries again every day; `ujust update` tries now |
| The disk is full | Free some space, then run `ujust update` |
| TGOS's signature could not be verified | Restart the PC. If it comes again, see [Updates](install-and-recovery.md#6-updates). The PC refused the update to protect you, so do not turn that check off |
| A package that you added does not fit | `sudo rpm-ostree uninstall NAME`, then `ujust update` |
| A newer version is out, but the update server didn't offer it at the last update | Run `ujust update` and restart. If the page Updates still says it, load the version by its number. [Updates](install-and-recovery.md#6-updates) has the steps, and says how to get back to daily updates |
| Updates wait for a restart | Restart the PC within a week. You picked another version in the boot menu, and updates go on in the one that you use otherwise. After a week they go on here, and the settings that you changed in the other one are lost ([more](install-and-recovery.md#61-an-older-version-for-one-start)) |
| Only that it did not work | Run `ujust update`. The last lines say why |

## "A notice says a disk is failing, data is damaged or files can't be saved, or that two disks hold the same TGOS"

- **"The disk ... is failing"**: copy your files to another disk **now**, before you do anything else. Then replace the disk. If TGOS is on it, install TGOS on the new one
  ([Install from the ISO](install-and-recovery.md#2-install-from-the-iso)).
- **"The disk ... shows warning signs"**: the disk still works, but it has had errors. Keep a copy of your files on another disk.
- **"The disk ... couldn't read some of its data"** or **"... couldn't save some data"** (from version 0.9 on): the disk answered with an error. Copy your important files to another disk **now**.
  Then make sure that the connection is not the cause:
  - A disk with a cable: shut down and press the cable in firmly at both ends.
  - An SSD on the mainboard (its name begins with `nvme`): shut down and take the PC off the power for ten seconds. If the notice comes again, install the newest BIOS and the newest firmware of the SSD, from their makers' pages. Mind [the BitLocker key](#four-things-to-know-first) first.

  If the notice still comes, replace the disk.
- **"Some data from the disk ... came back damaged"** (from version 0.9 on): TGOS checks what it reads from the disk, and something was not what had been saved. Copy your important files to another disk **now**. Then:
  1. Let the launcher check the files of your games, also of those that still start. In Steam: right-click the game, **Properties**, **Installed Files**, **Verify integrity of game files**. A file of your own that no longer opens has to come from a copy.
  2. If the memory (RAM) runs overclocked or with a memory profile (XMP or EXPO), turn that off in [the BIOS settings](#four-things-to-know-first). Mind the BitLocker key first. Bad memory damages files on a disk that is fine.
  3. As long as a damaged file is still there, the notice comes again, once a week at most. If it comes although you have repaired your games and replaced the files that don't open, have the memory tested.
     If the memory is fine, replace the disk.
- **"TGOS can't save your files right now"** or, after the next start, **"The disk stopped saving files"** (from version 0.9 on): something went wrong while saving, and TGOS stopped writing to the disk to protect your files. What you do now isn't saved.
  1. Copy your important files to another disk or a USB stick **before** you restart. If your folders don't open, go on with step 2 and copy the files after it. With two disks in the PC, the second message says which one to copy from.
  2. Restart the PC if you haven't yet. If it doesn't start, [the installer's stick is the way to your files](#nothing-starts-at-all).
  3. If the disk was almost full, delete something big.
  4. If the notice comes again, make sure that the disk's connection is not the cause: the two steps are above, in the entry "couldn't save some data".
     If it still comes, turn off any overclock and memory profile (XMP or EXPO) in [the BIOS settings](#four-things-to-know-first). Mind the BitLocker key first. Then have the memory tested. If the memory is fine, replace the disk.
- **"Two disks hold the same TGOS"**: one disk is a copy of the other, for example after you moved to a larger one. The PC cannot tell them apart, so files and updates may go to either one.
  Shut down and unplug the disk that you do not want to use. The notice names both by model and size.

## "A notice says a card has errors, or can't be opened"

From version 0.9 on, TGOS looks at a memory card before it opens it, and deletes nothing on it. With errors it opens the card for reading only, so that nothing new goes over your files.

1. **Save nothing new on the card.** Don't press **Try to Fix** next to it in the desktop's list of devices, and say no when Windows offers to repair it: a repair can delete files.
2. **Copy the files that still open** to another disk.
3. Go on with what the notice says:
   - **It names the app Disks:** open **Disks**, choose the card and its partition, open the menu of the partition and choose **Repair Filesystem**. A damaged file can be gone after that.
   - **It says not to press "Try to Fix":** don't repair the card at all, or it can lose the other files too. The free program PhotoRec finds photos, videos and documents on such a card and saves them to another disk. It is part of TestDisk, from
     [its maker's page](https://www.cgsecurity.org/wiki/PhotoRec), for Windows, Mac and Linux. In TGOS, `brew install testdisk` in a terminal installs it. When your files are back, format the card. **[UNTESTED]**
   - **The card can't be opened, and the notice says not to repair it** (a card with btrfs, the kind that TGOS makes for games): `lsblk -po NAME,SIZE,FSTYPE` names the card, for example `/dev/mmcblk0p1`. Type `sudo mkdir -p /tmp/card`, then
     `sudo mount -o ro,rescue=all /dev/mmcblk0p1 /tmp/card` with that name. Your files are in `/tmp/card` **[UNTESTED]**. A card with nothing but games is quicker to format, and Steam loads the games again.
   - **The check took longer than five minutes:** on a very large card that is normal. Close the card in the file manager and open it there again to save something on it.

| What you see | What to do |
|---|---|
| Two people use this PC, and a card opens for the wrong one, or for nobody | Take the card out and put it in again. While you are at the screen, open it in the file manager |
| A card or a drive doesn't open, and another Linux on this PC was hibernated instead of shut down | Start that Linux and shut it down. It can still be using the card, and files on it could be damaged |
| You can't save on a card that has no errors | Look for the lock switch at the side of an SD card |

## "Nothing starts at all"

You need a USB stick with the TGOS installer. No stick any more? Make one on another PC:
[Install from the ISO](install-and-recovery.md#2-install-from-the-iso), steps 1 and 2. Start the broken PC from the stick with
its one-time boot menu key (often F8, F11 or F12), with Secure Boot on.

**If you want your files first:** choose "Troubleshooting", "Rescue a TGOS system", type `1`, press Enter. An encrypted disk
asks for its passphrase (US keyboard layout). Press Enter again for a command line. Your files are in `/mnt/sysimage/home`.
Copy them to another disk, not to the stick that you started from. That needs some Linux knowledge, so ask for help. `exit` restarts.

**If it says "No Linux systems found" or that an error occurred while mounting, or if that folder is empty,** the disk may take no more data. Open it for reading only: `lsblk -po NAME,SIZE,FSTYPE` lists the disks of the PC with their sizes. The largest line with `btrfs` on TGOS's disk begins with a name such as `/dev/nvme0n1p3`, or `/dev/mapper/luks-...` with an encrypted disk that is open already. Type `mkdir /tmp/files`, then `mount -o ro,rescue=all /dev/nvme0n1p3 /tmp/files` with that name. Your files are in `/tmp/files/home`. If there is no such line, only one with `crypto_LUKS`, the encrypted disk is still closed: first type `cryptsetup open --readonly /dev/nvme0n1p3 files` with that line's name and give the passphrase, then take `/dev/mapper/files` for the mount **[UNTESTED]**.

**Reinstalling erases the disk you choose, with all files on it,** also your files in TGOS: they lie on the same partition as the
system. With Windows on the same disk, delete only TGOS's two partitions; a wrong click can delete Windows. Read [Install from the
ISO](install-and-recovery.md#2-install-from-the-iso) before you start.

## Still on 0.1.8?

> To see your version, run `rpm-ostree status` and look for `tgos.0.1.8`.
> 0.1.8 has no page Updates, no `ujust tgos-updates back` or `status`, and no notice at the login about updates. To leave a bad
> update:
>
> 1. In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`.
> 2. Run `ujust tgos-updates hold` and answer yes. Then restart.
> 3. The PC now gets no updates. Once a version newer than the bad one is out, run `ujust tgos-updates`.
>    Running it earlier would load the bad version again.
>
> If you installed extra packages with `rpm-ostree install`, read [Updates](install-and-recovery.md#6-updates) first: both lines of the
> boot menu can then be the same version, and that section says how to keep an older one.
>
> **The screen stays black instead of the login screen, or after the login:** the disk may be full (KI-229 and KI-235, both fixed since 0.1.10). Press
> `Ctrl`+`Alt`+`F3`, log in with your name and password, and type `df -h /var/home`. If it says 100 %, delete something large, for example a
> game's folder below `~/.local/share/Steam/steamapps/common`, and KDE's picture cache with `rm ~/.cache/*.kcache`. Then type
> `systemctl reboot`.

## What to send when you ask for help

**About a game that closed, the graphics card or a crash** (from version 0.9 on): open **TGOS Security**, choose **Problems**, open the report and press **Copy this report**. Then paste it
into your message. `ujust tgos-why` prints the one about the last game in a terminal.

**About anything else,** these commands only look and change nothing:

- `ujust tgos-updates status`: versions and updates (not on 0.1.8; use `rpm-ostree status`).
- `sudo tgos status`: every security check.
- `journalctl -b -1 -p err`: errors from the start before this one.

The output can contain your PC's name, your user name and other details, and on a PC with several accounts also what other people's programs did.
Read it before you post it in public.

The full guide, with its test records: [Installing, updating and recovering TGOS](install-and-recovery.md).
