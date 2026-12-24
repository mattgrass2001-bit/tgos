# A PC at work doesn't go to sleep by itself (KI-560, D-475, E-950)

**The fault.** Plasma puts a PC on mains power to sleep after 15 minutes without a key, a mouse or a controller. It doesn't look at what the PC does. A long Steam download stops, and a game in which
the player waits (a login queue, a long cutscene, an autopilot) loses its connection, unless the program itself asks Plasma to wait. Read in PowerDevil 6.8.4 and in the base: the default is there in
TGOS 0.1.10 and in Bazzite, and neither has a setting of its own for it.

**The change.** [`tgos-stay-awake`](../../../image/files/usr/libexec/tgos/tgos-stay-awake), a small program in the person's session, looks once a minute whether a game that Steam started is open, or whether the network,
the disks or the processors had work in the last ten minutes. While that is so it asks Plasma to hold off the sleep, with the call that a video player uses. Why a program and not a setting: [D-475](../../../docs/decisions.md#d-475).

## What was read (THEORETICAL)

In the source of PowerDevil 6.8.4, KIdleTime and kde-cli-tools:

| Question | Answer |
|---|---|
| After how long does Plasma sleep? | 15 minutes on mains power, 10 on battery, 5 on a low battery; never by itself in a virtual machine |
| What does an entry in the list of blocked actions hold off? | Only the sleep after idle time. "Sleep" in the menu, the power button and the lid go another way and don't look at the list |
| When does it begin to count? | 5 seconds after the call |
| What does a change of the list do? | It counts the idle times of the screen and the sleep anew. So the program makes one entry and leaves it alone, and the PC sleeps 15 minutes after the work ends, not at once. The screen doesn't light up |
| What if the program ends, or Plasma's? | The entry goes when its program leaves the bus. After a restart of Plasma's program the list is empty; the program notices the new owner of the name and makes the entry again |
| Can the person say no? | Yes: Plasma's battery menu lists the entry under the name TGOS and can block it for good |

## With the base's own programs in a container

[`container/`](container/): the unpacked base of the image, its own `kwin_wayland` (without a screen) and its own `org_kde_powerdevil`, a stand-in for logind that writes down each call of `Suspend`, and `tgos-stay-awake` with shorter times (the
difference is at the head of [`output.txt`](container/output.txt)). Plasma's sleep was set to 20 seconds. What the PC does came from made-up files. Lines of other programs that found no service in the container are left out of the output. Times in seconds:

| Time | What happened | `Suspend` |
|---|---|---|
| 789.6 | PowerDevil starts, nothing is at work, the program runs | at 810.0, 20 s later |
| 824.6 to 884.7 | a game is open for 60 seconds | none by itself |
| 839.6 | PowerDevil is ended and started again: the entry is there again | none |
| 868.7 | "Sleep" as from the menu, while the entry is there | at once |
| 884.7 | the game ends, the program lets go a second later | at 906.0, 20 s after that |
| 921.7 | the processors are at work for 45 seconds | none |
| 967.8 | the program is killed, and its entry is gone | at 987.0, 20 s after its last entry |

The program needed 31 MiB of memory.

## Tests

`tests/test_stay_awake.py` (28): each kind of work alone and each just below its bound; a download that pauses; a device that comes in between; the battery of a mouse; a power supply; the restart of Plasma's program; no answer; the
unit and its link. The lab's case `a-pc-at-work-stays-awake` does the same with a whole PC: without the program it sleeps with a game open, with it the PC stays awake, and after the game it sleeps.

## Limits

- On battery nothing is held: a laptop that is left alone saves its battery, and a download stops there after 10 minutes.
- The bounds (30 MB in the network, 600 MB on the disks, 300 seconds of one processor core, each in ten minutes) are reasoned, not measured on PCs. A PC with a busy program in the background stays awake for as long as that works.
- A game that is left open keeps the PC awake for good. A paused game can't be told from a login queue from outside.
- Games of Heroic, Lutris and others count by their work (network and processors), not by their name. Heroic and Lutris ask Plasma themselves.
- The screen still locks and goes dark after its own times.
- No real PC has slept or stayed awake with it **[UNTESTED]**.
