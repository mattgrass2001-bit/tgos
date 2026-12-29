# A PC at work doesn't go to sleep by itself (KI-560, D-475, E-950)

**The fault.** Plasma puts a PC on AC power to sleep after 15 minutes without a key, a mouse or a controller. It doesn't look at what the PC does. A long Steam download stops, and a game in which
the player waits (a login queue, a long cutscene, an autopilot) loses its connection, unless the program itself asks Plasma to wait. Read in PowerDevil 6.8.4 and in the base: the default is there in
TGOS 0.1.10 and in Bazzite, and neither has a setting of its own for it.

**The change.** [`tgos-stay-awake`](../../../image/files/usr/libexec/tgos/tgos-stay-awake), a small program in the person's session, looks once a minute whether a game that Steam started is open, or whether the network,
the disks or the processors had work in the last ten minutes. While that is so it asks Plasma to hold off the sleep, with the call that a video player uses. Why a program and not a setting: [D-475](../../../docs/decisions.md#d-475).

## What was read (THEORETICAL)

In the source of PowerDevil 6.8.4, KIdleTime and kde-cli-tools:

| Question | Answer |
|---|---|
| After how long does Plasma sleep? | 15 minutes on AC power, 10 on battery, 5 on a low battery; never by itself in a virtual machine |
| What does an entry in the list of blocked actions hold off? | Only the sleep after idle time. "Sleep" in the menu, the power button and the lid go another way and don't look at the list |
| When does it begin to count? | 5 seconds after the call |
| What does a change of the list do? | It counts the idle times of the screen and the sleep anew. So the program makes one entry and leaves it alone, and the PC sleeps 15 minutes after the program lets go, not at once. The screen doesn't light up |
| On AC power or on battery? | What UPower says (`OnBattery`), for Plasma and for the program: the battery of a mouse is none, and a UPS is one |
| What if the program ends, or Plasma's? | The entry goes when its program leaves the bus. After a restart of Plasma's program the list is empty; the program notices the new owner of the name and makes the entry again |
| Can the person say no? | Yes: Plasma keeps the entries under the name of their program and can block one for good. KDE's battery menu shows them, and in TGOS's own look the status panel, on its page Power Mode (Battery on a laptop) |

## With the base's own programs in a container

[`container/`](container/): the unpacked base of the image, its own `kwin_wayland` (without a screen) and its own `org_kde_powerdevil`, a stand-in for logind and UPower that writes down each call of `Suspend`, and `tgos-stay-awake` with shorter times (the
difference is at the head of [`output.txt`](container/output.txt)). Plasma's sleep was set to 20 seconds. What the PC does came from made-up files. Lines of other programs that found no service in the container are left out of the output. Times in seconds:

| Time | What happened | `Suspend` |
|---|---|---|
| 3093.2 | PowerDevil starts, nothing is at work, the program runs | at 3114.0, 20 s later |
| 3128.3 to 3188.3 | a game is open for 60 seconds | none by itself |
| 3143.3 | PowerDevil is ended and started again: the entry is there again | none |
| 3172.3 | "Sleep" as from the menu, while the entry is there | at once |
| 3188.3 | the game ends, the program lets go a second later | at 3209.0, 20 s after that |
| 3225.3 | a game is open and the PC runs on its battery: no entry. On AC power again, there is one | none |
| 3244.4 | the processors are at work for 45 seconds | none |
| 3289.5 | the program is ended, and its entry is gone | at 3310.0, 20 s after that |

The program needed 31 MiB of memory.

**Answers that come late.** [`late.sh`](container/late.sh) lets Plasma's program or the bus stand still for 14 seconds, as in a shortage of memory, while the program asks for the entry or gives it back. The first version waited five seconds for an answer. After the three rounds
Plasma's list had two entries of a program that knew of none, and the PC didn't sleep anymore. This version waits as long as it takes: the list is empty after each round, and the PC sleeps 20 seconds later ([`late-output.txt`](container/late-output.txt)).
In the first round both show a `Suspend` at the end of the standstill: Plasma's idle time was over before its program could read the call.

## A whole TGOS with KDE (VIRTUAL)

The lab's case `a-pc-at-work-stays-awake`, with Plasma's sleep set to 3 minutes and a game of Steam's as a stand-in ([`lab-run-52410131432.txt`](lab-run-52410131432.txt), 5 checks, 0 failed). Without the program the PC slept 3.0 minutes after the last input, with
the game open. With it the PC stayed awake for the 8 minutes that the case waits, and slept 4.0 minutes after the game had ended. Two earlier runs with earlier versions ended the same way.

## Tests

`tests/test_stay_awake.py` (151): each kind of work alone and each just below its bound; a download that pauses; short jobs now and then, which are no work; numbers that go up and down around a bound; the swap; a device that comes in between; the battery; the restart of
Plasma's program at each moment; an answer that is late; no answer; the unit and its link. 70 of the first 127 fail with the first version. The lab's case `a-pc-at-work-stays-awake` does the same with a whole PC: without the program it sleeps with a game open, with it the PC stays awake, and after the game it
sleeps.

## What the reviews found

The first one found eight faults, all repaired: a late answer that left an entry for good (above); a large mail every quarter of an hour kept the PC awake for good, and a load near a bound changed the list again and again; what a game had done kept the PC awake for ten more minutes; the swap counted as work of the
disks; a look that came a little late cut the ten minutes to nine; a UPS counted as AC power; the help page named the wrong symbol for a PC without a battery and said 15 minutes for a download too. What the review read in Plasma and systemd agreed with the table above, and the unit with its
restrictions ran under the base's own systemd.

The second one found five more in the repaired version, all repaired: a job of one to four minutes every 10 to 20 minutes, a backup or an indexer for example, still kept the PC awake for good (now five of the ten minutes need their part of the work, and two to stay awake); the journal's last line named the
first kind of work and not the present one, and the help page points there; three tests about late answers passed with the fault that they were written for, because their stand-in for the bus gave a wrong name; two texts were not exact. 31 of today's 127 tests fail with that version.

A third look found no fault in the program, but in its tests: of 19 faults that were planted in the program and its unit they missed 12, for example a look every ten minutes, a wrong name on the bus, and work of the kernel or bytes sent that didn't count. They notice them now.

A third review found two faults in the program, both repaired. A load of 0.4 of a processor core kept the PC awake for good once more than half of a core had been busy, as while somebody uses the PC: three quarters of a bound were enough to stay awake, without an end. Now they are for half an hour after the whole bound was reached last. And what a game had done in its last minute counted as work, so that the PC could sleep ten minutes late. It also found help texts for a part of KDE that TGOS's own look replaces, and limits that were not written down. The runs in a virtual PC above are from before these repairs.

That review also planted faults that no test noticed: the unit in another slice, the battery asked for on the wrong bus, a program that the image doesn't start. Tests hold them now. Three smaller changes came with them: no answer about the battery counts as battery, the program takes its entry back when it is asked to end, and its line in the journal says what it asks of Plasma,
because Plasma takes an entry also when the person has refused TGOS for good. The build stops when the base's Plasma no longer has the interface that the program uses.

The search for edge cases found one more on 2026-12-29 (NB-72): with two people logged in, a quiet game of the one didn't keep the PC awake while the other's desktop was on the screen, and the game lost its connection. The program now looks for the games of everybody who is logged in (UNIT, with made-up control groups). The lab's case
has a game in a second account since then, which also shows whether one account may read the groups of the other. It has not run with that yet.

## Limits

- On battery nothing is held: a laptop that is left alone saves its battery, and a download stops there after 10 minutes.
- After a download or a copy the PC sleeps later than after a game: 4 to 10 minutes in which the work still counts, and then Plasma's 15.
- If the program is ended while Plasma's program hasn't read its call yet, the entry stays until Plasma's program starts anew. Both must stand still at that moment. So does an entry that the person has refused and allowed again, if the program is killed hard after that; when it is asked to end it takes its entry back.
- The bounds (30 MB in the network, 600 MB on the disks, 300 seconds of one processor core, each in ten minutes) are reasoned, not measured on PCs. A PC with a program in the background that keeps half of a core busy stays awake for as long as that works.
- A game that is left open keeps the PC awake for good, also when somebody put the PC to sleep and something woke it. A paused game can't be told from a login queue from outside.
- Games of Heroic, Lutris and others count by their work (network and processors), not by their name. Heroic and Lutris ask Plasma themselves.
- The screen still locks and goes dark after its own times.
- A job of five minutes and more out of every 20 keeps the PC awake for good.
- A copy slower than about 1 MB/s doesn't count as work of the disks.
- Music from a player that doesn't ask Plasma by itself, and a long job that only the graphics card does, don't count as work.
- Work counts after about five minutes, near a bound after up to ten. With a sleep time of five minutes or less in Settings the PC can sleep before that.
- No real PC has slept or stayed awake with it.
