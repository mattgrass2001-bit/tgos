# What happens when the graphics card hangs (E-580, E-581, E-582)

For the version after 0.1.10. Decisions: [D-290](../../../docs/decisions.md#d-290) (three keys that restart a PC with a dead screen), [D-291](../../../docs/decisions.md#d-291)
(TGOS says that the card stopped) and [D-292](../../../docs/decisions.md#d-292) (what we looked at and left alone).

**Level.** What the drivers, the desktop and the games do was read in their source and in the image's own files: **THEORETICAL**. No card was made to hang, on no PC, and **no virtual machine can show it**: a VM's
graphics card is a stand-in with another driver. TGOS's messages were tested with the drivers' own lines (UNIT) and, in a whole virtual PC, with the same lines written into the kernel's log by root (VIRTUAL).
The keys were pressed on virtual PCs with the image's own kernel (VIRTUAL).

**Since E-953** TGOS also knows a card that doesn't wake up after a sleep, a screen that stops without a stop of the card, and NVIDIA's error with the card's memory, and a card that died hours before the restart is told too:
[its own record](../memory-and-card-reasons/README.md), [D-477](../../../docs/decisions.md#d-477).

## The short answer

| What hangs | What the player sees | What TGOS does |
|---|---|---|
| **AMD, the usual case** (Radeon since 2017): one part of the card is restarted | The picture stands still for about two seconds. The game loses the card: it closes, shows an error of its own, or its picture stands still for good. Everything else goes on | A message in the game, and the reason in `tgos why` |
| **AMD, the part does not come back:** the whole card is restarted | The screen goes dark for a few seconds, and HDMI sound stops. Then the desktop comes back, or the login screen. The game, Steam and other X11 programs are gone, because the card's memory was lost | The same, and "Every open program loses its picture then" |
| **AMD, the whole card does not come back** | The screen stays black, or the last picture stays. The PC works on. A short press of the power button does nothing that can be seen; holding it cuts the power | The three keys. After the restart a message says what happened |
| **Intel** | Mostly only the game loses the card, after 0.6 to 7.5 seconds. If the driver gives the card up, the desktop stands still | The same as above |
| **NVIDIA** | One program's fault (Xid 8, 13, 31, 32, 69, 109) costs that program. If the card or its firmware is gone (Xid 79, 119 followed by 154, 120), only a restart helps | The same as above |

Recovery is switched on in all three drivers. Nothing in TGOS had switched it off, and there is no setting that makes it better for every card ([D-292](../../../docs/decisions.md#d-292)).

## What was read, and where

The base of 0.1.10, Bazzite 45.20261221: Linux 7.3.9-ogc1.1, Mesa 26.3.2, KWin and Plasma 6.8.4, systemd 262.2, NVIDIA's open modules 620.85.02. A second review checked these claims against the source, and what it corrected is
corrected here. The shipped files were read where a setting matters (the kernel's configuration, sysctl, udev, unit files).

**AMD** (`drivers/gpu/drm/amd`)
- Each queue of work has a limit of 2 seconds (`amdgpu_job.c`). First the driver restarts only that queue (GFX9 to GFX12). Other programs' work is written into it again, and only the program that hung is told that it lost the card. If the same work hangs again, all work of that queue is lost. Cards up to the Radeon RX 500 (GFX6 to GFX8) have another first step, a soft reset of the part (`IP block soft reset`).
- If that fails, the whole card is restarted (MODE1 on RX 6000, 7000 and 9000, MODE2 on chips inside a processor, BACO or MODE1 on older cards). After MODE1 and BACO the driver counts the memory as lost, and every program's connection to the card ends, the desktop's too.
- If that fails too, the driver sends no event to the desktop, and its last line in the log is all that there is. By the source, the outputs stay off, and a later step can wait for a lock for ever.
- `GPU reset(N) failed` and `GPU Recovery Failed` do not prove a dead card: they also come when only the step before the restart had failed. TGOS therefore says "the driver could not restart it" only in a message, and restarts nothing because of it.

**Intel:** i915 (up to Arrow Lake and Arc A) and xe (Lunar Lake, Arc B and later) restart one engine, then the whole graphics unit, and else declare the device "wedged". Neither tells the desktop of a hang that was repaired (i915 sends an event of its own, `RESET`, which KWin does not read).

**NVIDIA:** its firmware ends the channel of the program that failed and logs an Xid. We found no code in the open modules that restarts the card and goes on. The driver tells the desktop nothing. So TGOS says "the driver ended the work of the program that had
failed" there, and for the numbers 13, 31, 32 and 69 "reported an error" in place of "stopped answering". The number 109 stands in the strings of the firmware, 8 in public reports; the others are in the modules' source.

**Mesa and the games:** RADV (Vulkan) reports `VK_ERROR_DEVICE_LOST` to the game, and the game decides. radeonsi (OpenGL) ends a program that did not ask to be told. Xwayland does not ask, so a restart of the whole AMD card ends it, and with it Steam and
every Windows game that runs through it (the same weak point as [KI-82](../../../docs/known-issues.md)).

**The desktop:** KWin rebuilds its picture. If it cannot, it quits, and the login screen comes back. It has a message of its own, "Graphics card … was reset", which Plasma hides while a game fills the screen, and which does not name the game. Its watchdog is built in and not switched on.

**A dead screen:** the desktop keeps the power button for itself (PowerDevil holds systemd's lock for it). A short press opens the question about leaving, which nobody can see, or nothing if KWin is stuck. Holding the button cuts the power after about 4 seconds, before systemd's own
long press of 5 seconds. Bazzite allows none of the kernel's emergency keys but "write everything to the disk" (`kernel.sysrq = 16`), and Ctrl+Alt+Del does not reach the kernel while a desktop runs.

**Bazzite's rule for a hang** (`80-gpu-reset.rules`) cannot work here: it waits for `RESET=1` from `card0`, which amdgpu, xe and NVIDIA never send, and restarts sddm, which is not in the image. It does no harm.

## What people report

A web search and AMD's public tracker, 2026-08-01 to 2026-12-22. Of 57 reports there that say how it ended, the desktop came back in 8, the session was lost in 20, the PC stayed black or frozen until a restart in 17, and it varied in 12. **These numbers say nothing about how often each
case happens**: whoever gets only a closed game writes no report. The closest one to this image is [drm/amd 6317](https://gitlab.freedesktop.org/drm/amd/-/issues/6317) (the same Bazzite, kernel, Mesa and Plasma, RX 9070 XT): two hangs ended with a restart of a part, the third with a
restart of the whole card after which no picture came. For NVIDIA the driver in TGOS has a fault of its own with a full graphics memory ([KI-337](../../../docs/known-issues.md)), which TGOS names since [E-953](../memory-and-card-reasons/README.md).

Those reports were read through GitLab's public interface, although gitlab.freedesktop.org asks automated readers to stay away and [our own rule](../../../docs/upstream/README.md#what-each-project-says-about-ai) says so. That was a mistake, and is not to be repeated. The texts are not in this repository.

## Does TGOS read the drivers' lines rightly?

`src/tgos/graphics.py` ran once over the log lines in 298 of those reports (UNIT: real lines, from other people's PCs).

- 116 reports gave a stop, with the state that the report's own log shows. Many are "it is not known whether it came back", because a report holds only a part of the log.
- 37 more hold a word like "ring … timeout" but gave none: they tell it in prose, or their lines lack the card's address, which the kernel always writes.
- How long a restart took, where the log shows both ends: a part of the card 0 to 0.1 seconds (after the 2 seconds of waiting); the whole card 0, 1, 1.4, 3, 4.7, 5, 5.4, 5.7, 6.5, 14.3 and once 57.8 seconds. So TGOS waits 10 seconds before it says anything, and since 2026-12-24 up to 70 while the driver has not written how it ended ([D-385](../../../docs/decisions.md#d-385)): the message "restart the PC" came too early for the two slowest of these.
- It showed three faults, all repaired: the last line of an unfinished restart was not the one that was quoted, a hang of the part for video was told like one of the picture, and more helper programs of browsers had to be known by name.

The lines in `tests/test_graphics.py` are such lines, or the texts in the drivers' source. The base's own `journalctl` (systemd 262.2) was run on a journal made of them, with the arguments that TGOS gives it: it finds the stop, its end and the start before (UNIT).

Three independent reviews followed. The first found, among other things, that a repaired part of an older Radeon was called lost, and that the sentence about programs which forbid a shutdown was wrong. The second found that a card which came back only after the game had ended was called lost,
that a second stop soon after a first one was not told, and that a later login went back to an older stop. The third, a short one of these repairs, found that a slow restart was told twice. Each repair has a test that fails on the code before it.

## The three keys (E-581, VIRTUAL)

[lab/cloud/crash-lab.sh](../../../lab/cloud/crash-lab.sh), case `keys`: the base's kernel 7.3.9 and systemd in QEMU without KVM, TGOS's unit, and keys pressed on the machine's own keyboard. As under a desktop, the console did not read the keyboard, except in the last row. The log: [keys.log](keys.log).

| Pressed | Seen |
|---|---|
| left Ctrl, left Alt and Delete for 2 seconds | nothing |
| the same and A for 7 seconds | nothing |
| the right Ctrl, left Alt and Delete for 7 seconds | nothing |
| left Ctrl, left Alt and Delete for 7 seconds | after 4 seconds nothing, after 5 a shutdown in order, then a start |
| once more for a second, while the shutdown hangs | the kernel restarted the PC at once |
| after `systemctl restart tgos-restart-keys.service` | they work as before |
| after a key was pressed and the same keys were written to the kernel's setting once more | they do nothing any more: a fault of the kernel ([draft](../../../docs/upstream/graphics-hangs.md)). TGOS's unit writes only once |
| after Ctrl+Alt+PrtSc, with Ctrl let go first: Ctrl and Alt for 7 seconds | a restart without Delete: a fault of the kernel (the same draft) |
| the same, then A, then the three keys for 7 seconds | nothing: the keys are dead until the next start (the same fault) |
| the three keys where the console reads the keyboard, as at a text login | an ordinary restart in less than 4 seconds: the kernel hands Ctrl+Alt+Del to systemd there. *(Corrected with E-738: this said that systemd forced the restart because the held keys repeat. The log shows an ordinary one, and this keyboard repeats nothing.)* |

The first two runs were wrong, and we keep what they taught: the console read the keyboard in all or in some of their starts, so that a restart there was systemd's and not that of the three keys. Now every start says after four seconds that the PC still runs.

**While a program forbids a shutdown** the first press does nothing at all. The kernel starts `/sbin/reboot` and does not wait for its answer (`UMH_WAIT_EXEC` in `kernel/reboot.c`), and systemd 262 refuses root as well. `sysrq.c` keeps the request, so the next press of the three keys, even a short one, restarts the PC
at once. We had first written that the kernel restarts the PC at once there; the first run in a whole PC and a second review showed that it does not.

## In a whole virtual PC (E-582, VIRTUAL)

[lab/edge-cases.py](../../../lab/edge-cases.py), case `a-dead-screen-and-three-keys`, on GitHub's machines with KVM: the developer build of the day with this change over it, installed on an empty disk, with Secure Boot, a virtual TPM and Plasma. **A VM's graphics card cannot hang**, so root wrote the driver's lines
into the kernel's log, and the game was a stand-in in Steam's log. What the PC said: [whole-pc.txt](whole-pc.txt).

| Step | Seen |
|---|---|
| The three keys for one second, and a short press of the power button | nothing, and Plasma's question whether to switch off |
| The lines of a part that was restarted, while a game runs | the message in the game after ten seconds ([picture](card-came-back.png); its words have changed since, [D-385](../../../docs/decisions.md#d-385)). After a minute an ordinary message takes its place: it leaves the screen ([picture](card-came-back-a-minute-later.png)), and the bell in the bar shows that Plasma's list has one |
| The game ends | `tgos why` names the graphics card, and there is no second message |
| The lines of a card that does not come back, while another game runs | the message says that the driver could not restart it, and to restart the PC ([picture](card-is-gone-on-the-screen.png)) |
| KWin is stopped, so that nothing is drawn any more; a short press of the power button | nothing |
| The three keys for seven seconds | a shutdown in order, and the desktop again after about a minute (56 to 73 seconds in the four runs). TGOS does not call it a crash |
| The next login | the message that the card had stopped before the restart, and the three keys for the next time ([picture](card-the-next-login-on-the-screen.png)) |
| The three keys for seven seconds while a program forbids a shutdown | nothing |
| The three keys for half a second after that | `sysrq: Resetting`, and the PC starts again at once |

SELinux refused none of it. The first of four runs failed in four checks. What the program had printed reached the journal only at its end, so the reports were missing there: now it writes at once. And we had expected a restart at once in the step before the last. The second passed. The third,
after the repairs of the reviews, failed in one new check: it waited for a signal that Plasma sends only for a message without buttons. The fourth is the one in the file, with the program as it is now.

### Is the message on the screen? (E-741, VIRTUAL)

Two of the four pictures of that run did not show their message. The case took each picture as soon as the desktop had accepted the message, and Plasma draws it a moment later. On the picture of the card that does not come back Plasma had only made room for it, and on the one after the login
the desktop's bar was not there yet. So the record claimed more than it showed: nobody had seen the message after the login, which is the one that matters after a black screen.

The case now looks at the screen itself. An urgent message has an orange edge, four points wide, that nothing else on this desktop has. The case waits up to 45 seconds for it, takes the picture then, and fails without it. Before each message during the game it checks that no urgent one is there,
and after a minute that it has gone. On the twelve pictures of two later runs (not in the repository) it finds each urgent message that a person sees there, and nothing else. The run with it, on the published developer build `dev-g2f6bb7a`: 31 of 31 checks ([output](whole-pc-on-the-screen.txt)). All three messages were on the screen, those during a game at
the first look, the one after the login at the second, a second later. The program did not change for it. The two empty pictures are replaced by those of this run; `whole-pc.txt` still names them.

The clock in the bar is a minute behind on some of these pictures. That is Plasma's own clock. It was so in the four runs whose pictures we compared, and also in a look without a game ([output](the-bars-clock.txt), [seven looks](the-bars-clock.png)): from 08:16:03 to 08:16:57 it showed 08:15, and at 08:17:03 it showed 08:16.
After a login it is right. We did not find the reason, and do not know whether a real PC shows it too.

## Keys that are held on (E-738, VIRTUAL)

With a dead screen nobody sees when the five seconds are over, so people will hold the keys for longer. A new case with a USB keyboard, `the-three-keys-on-a-second-keyboard`, held them for seven seconds: the PC restarted, but the log of the start before had no clean end ([held-the-first-time.txt](held-the-first-time.txt)). The earlier runs had not shown it, because QEMU's built-in keyboard (PS/2) does not repeat a key that is held,
and a USB keyboard does. Real keyboards repeat.

The cause, seen in the log of the PC: the kernel starts the restart after five seconds, the desktop ends, and the text console behind it reads the keyboard again. It hands the held keys to systemd as Ctrl+Alt+Del about 30 times a second, and systemd's own setting `CtrlAltDelBurstAction=reboot-force` ends everything at once, before most services were stopped, among them the one that finishes an update:
`Forcibly rebooting: Ctrl-Alt-Del was pressed more than 7 times within 2s`. A changed kernel parameter waited for the restart, as an update does. Whether it was there afterwards says whether an update would have been.

| The keys on a USB keyboard | systemd's setting | The restart | The change that waited |
|---|---|---|---|
| let go after 5.6 seconds | as in the base | in order | there |
| 7 seconds | as in the base | **forced** | **lost** |
| 15 seconds | as in the base | **forced** | **lost** |
| 15 seconds | `none` | in order | there |
| 7 seconds | `none` | in order | there |

Each row once, all on one PC ([held-usb-keyboard.txt](held-usb-keyboard.txt); published developer build `dev-g6be84dc`). The case for it was made for this question only and is not in the lab's list. On the built-in keyboard, which repeats nothing, all five restarts were in order; no change waited there ([held-built-in-keyboard.txt](held-built-in-keyboard.txt), `dev-gd4db2a8`). The PC started again each time, and TGOS called none of it a crash. The lost change was not reported by anything.

The case that stays in the lab's list now holds the keys for twelve seconds, with a change that waits. On the build without the repair it failed at these two checks ([held-before-the-repair.txt](held-before-the-repair.txt)). A third check failed there for a reason of its own: the case asked the kernel for the pressed keys before the USB keyboard had
said all three. It waits a second now.

Now `/usr/lib/systemd/system.conf.d/90-tgos-restart-keys.conf` sets `none` ([D-290](../../../docs/decisions.md#d-290), item 5). In a whole PC with this change over the developer build of the day, the keys held for twelve seconds on a USB keyboard
restarted the PC in order, and the change that waited was there: 15 of 15 checks ([held-with-the-repair.txt](held-with-the-repair.txt)). The case of E-582, with a dead screen and with a program that forbids a shutdown, passed as before (25 of 25).

## What nobody has seen yet

- **A graphics card that really hangs under TGOS.** The lines of the drivers are real, the hang is not. If a TGOS PC ever has one, `journalctl -k -b -1 | grep -E "amdgpu|i915|xe |NVRM"` after the restart holds what is missing here.
- **The three keys on a real PC**, with its own keyboard **[UNTESTED]**.
- Whether the desktop, Steam and the games come back as the source says, on each kind of card.
- A shutdown after a card that did not come back. By the source the driver can hold it up (KI-336); for that there is the second press.
