# Red Dead Redemption 2 says "not entitled" at about every second start (E-1153)

2026-12-29, [KI-752](../../docs/known-issues.md). The logs and the two tests are PHYSICAL: the development PC, a Core Ultra 7 270K Plus with 8 fast and 16 slow cores, developer build `dev-g598eb3a`, the game from Steam with
Proton Experimental (`experimental-11.0-20261221`). **The cause is THEORETICAL.** One start of the game with the setting below has been seen, and it worked ([below](#the-next-starts-e-1154)).

The report: the game says that the account isn't entitled to it at about half of its starts. The game is owned, and the other starts work.

## What the logs show

We read the logs of Steam, of the Rockstar Games Launcher and of Social Club on that PC, and its journal. They hold account names and access tokens, so they are not in this folder.

- The launcher keeps its last ten logs, from 2026-12-27 and 2026-12-28. In all ten it signed in, and the servers answered each of its requests for the right to play (`GetTitleAccessToken2`, `GetEntitlementBlock`, `ExchangeTitleAccessToken`) with
  status 200 and result 0. It then started the game, and the game's window opened.
- In five of the ten the window closed after 26 to 59 seconds, and the game ended with exit code 0. In the other five it stayed open for 4 to 39 minutes. No log holds the message. Both starts right before the report were short ones; that the
  other three showed the message too is inferred.
- So the refusal comes from the game's own program, after the launcher and the servers had raised no error.
- What does not explain it: Steam's sign-in (short starts came up to 83 minutes after it, and a long one 9 seconds after it); a launcher left running (its log shows a full end before each of the next starts); the build of TGOS (starts of 63 to
  84 seconds in a row stand in Steam's log on 2026-12-18 and 2026-12-19 too, before the first 0.9 build was on that PC).

## What others report (read, not tried)

- Players on Windows with Intel processors of the 12th to 14th generation have the same error, now and then. One went from about one good start in five to ten of ten with the slow cores switched off in the BIOS
  ([thread](https://steamcommunity.com/app/1174180/discussions/0/3875969933572155076/)). Another kept only this game off the slow cores and wrote that it works
  ([thread](https://steamcommunity.com/app/1174180/discussions/0/3191361912818479547/)).
- Against it: in the same threads a program that keeps the processor busy during the start helped some people and not others, one person has the error on an i5-9600K, which has no slow cores, and one could not reproduce it on a 13900K. A race
  inside the game that the cores only make more frequent would fit all of this too.
- We found no statement by Rockstar about the cores, and no report from Linux.

## The two tests

1. [`cores.py`](cores.py) asks each core what processor it is. The fast and the slow cores give different answers in twelve places, such as the sizes of the caches and the kind of core ([output](cores.txt)). A check that compares two such answers could
   fail when the program was moved between them. Whether the game does that is not known, and we did not look into its protection.
2. [`setting.sh`](setting.sh) starts a small Windows program with that Proton in an empty prefix. With `WINE_CPU_TOPOLOGY=P` it sees 8 processors, and its threads may use cores 0 to 7 only ([output](setting.txt)). `P` is Proton's own word for the
   fast cores: Proton Experimental sets it by itself for DIRT 5. The source of Proton 10 does not know it; `WINE_CPU_TOPOLOGY=8` gives the same here.

## What to try, and what would prove it

In Steam, the game's **Properties**, **General**, **Launch Options**: `WINE_CPU_TOPOLOGY=P %command%` (tried in one start, E-1154). The game's check of its owner runs as before; only the cores are chosen.

At a rate of one failure in two, seven good starts in a row happen by chance once in 128 times. One start with the message is enough to show that the cores are not the whole cause. What the setting costs in frames per second was not measured.

## The next starts (E-1154)

2026-12-29 by the PC's clock, developer build `dev-g00708f6`, the same Proton and the same launcher. Read from the logs, and for the last start from the running game.

| Start | Setting | What happened |
|---|---|---|
| 1 | none | The game never started. Rockstar's launcher had asked for the right to play and got no answer that it logged; after ten seconds it wrote "Game launch validation timed out!" and ended. This is another failure than the reported one, and the only one of its kind in the 14 starts that we have logs of |
| 2 | none | The window closed after 28 seconds, exit code 0 |
| 3 | none | The window closed after 103 seconds, exit code 0. The game's second report of what the player does, which comes about 70 seconds after the window in every good start, is missing |
| 4 | `WINE_CPU_TOPOLOGY=P` | The game got past the check: the second report came after 70 seconds, and two minutes and a half after the window opened the graphics card was 99 % busy. 95 of its 110 threads were allowed on cores 0 to 7 only; the 15 others are the graphics driver's threads for its shader files (`disk$`) |

A new failure of this kind was reported right after start 3; that start 2 showed the message is inferred. The setting was added between starts 3 and 4, so the three failures say nothing about it.
Start 4 alone does not show that the setting helps: without it about every second start worked too.
