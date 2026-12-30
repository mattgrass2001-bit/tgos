# Does the interface answer at once? How it is measured

Every press on the desktop has to show an answer at once, and nothing may hitch while it moves. `bench/uiperf.py` measures both, for every part of the interface in the same way: the desktop, console mode,
the dashboard. It fails when a limit is broken, so a change that makes something slow is seen before it is merged.

(How fast games run is another question: [game-performance-measurement.md](game-performance-measurement.md).)

## How it works

1. A keyboard and a pointer that the kernel hands on like real ones (`/dev/uinput`) press what a person would press, 30 times for each step. The moment of the press is noted. For the start menu it is the
   moment when the Windows key is let go, for a click the moment when the button goes down.
2. KWin, which puts every picture on the screen, writes down when each one got there. It does that when it was started with `KWIN_LOG_PERFORMANCE_DATA=1`.
3. Both use the same clock. So the time from the press to the next picture is the time until a person sees that something happens, and a long pause between two pictures during a movement is a hitch.

The first round of a step is not counted: what is opened for the first time is read from the disk. A press is left out when something else moved within 150 ms before it. When that happens to more than half of
them, the step fails: nothing was measured.

## The numbers

| Name | What it is | Limit, drawn by the processor (a VM) | Limit on a graphics card |
|---|---|---|---|
| `first_ms` | from the press to the first new picture | 100 ms | 50 ms |
| `gap_ms` | the longest time between two pictures while something moves | 100 ms | - |
| `late` | pictures that came more than two refreshes after the one before | - | 1 in 100 |
| `done_ms` | from the press until everything is at rest | - | - |
| `frames` of a step at rest | pictures in ten seconds in which nobody does anything: a movement that never ends costs battery | 12 | 12 |

Two numbers stand for each: the median and the worst of all runs. The worst one counts. 100 ms is the time up to which people take an answer for immediate. A VM has no graphics card, so its times say nothing
about how smooth a real PC is. They do show what waits for a file, a program or another process.

## Use

```
python3 bench/uiperf.py run bench/ui/desktop.json --frames ~ --out result.json          # in the person's session; asks sudo for the keyboard and pointer
python3 bench/uiperf.py run bench/ui/desktop.json --frames ~ --limits card              # on a PC with a graphics card
python3 bench/uiperf.py compare before.json after.json                                  # two versions on the same machine
sudo python3 bench/uiperf.py cost                                                       # memory of the desktop, and its work in a minute in which nobody touches it
```

`--frames` is the folder in which KWin was started (for a session of Plasma the home folder). The variable has to be there when the session starts: `~/.config/environment.d/90-measure.conf` with
`KWIN_LOG_PERFORMANCE_DATA=1`. Take it out again afterward: the log grows with every picture. The cursor in text fields must not blink (`kwriteconfig6 --file kdeglobals --group KDE --key CursorBlinkRate 0`).

## A game is left alone

KWin makes a new picture for whatever moves, also for what lies behind a full-screen window and can't be seen. So nothing of the desktop may turn there.

```
python3 bench/uiperf.py alone --frames ~            # about a minute, in the person's session; needs no root
```

A program starts that never shows a window, so its ring turns in the bar for 20 s. A window that draws once then covers the screen, as a game does, and the pictures of the next 30 s are counted. At most 20 are allowed:
after 20 s the bar gives up on the program and closes the gap, once, in a quarter of a second. It fails too when an effect of KWin is active that could cost a game something. The glass behind the bar doesn't count: KWin
calls it active for as long as the screen isn't locked, and it doesn't keep a game from the shortest way to the screen (read in KWin 6.8.4).

Measured on 2026-12-29 in a container (Plasma 6.8.4, no graphics card, 60 pictures a second; UNIT): 953 pictures in 30 s before the repair (KI-724), 15 after it. With a mark that turns without an end it was 1799 before
and 0 after ([both runs and how they were arranged](../evidence/the-look/full-screen-game/README.md)). When the window lies on another screen, or another window is in front of it, the marks go on.

## The steps

A file in `bench/ui/` holds the steps of one part. Each step has a name and `press`: what is pressed, in these words.

| Word | What it does |
|---|---|
| `key 125`, `down 125`, `up 125` | a key, by its number in `linux/input-event-codes.h` |
| `move 960 300`, `move -197 -34` | the pointer; a minus sign counts from the right or from the bottom |
| `click`, `press`, `release` | the left button, where the pointer is |
| `right` | a click of the right button |
| `wheel 3` | the wheel, up; -3 is down |
| `sleep 0.6` | waits |
| `!` | the next word is the moment that counts. Without it, the first press is |
| `run COMMAND` | alone on its line: a command in the person's session |

`moves` is how long the movement lasts in ms. `ready` comes before each press, `back` after it, `before` and `after` once for all of them. `quiet` is how long it waits before the press, `runs` replaces the 30,
and `limit` replaces a limit for this step where the processor draws; the reason belongs into the file's record. A step that is over a limit is printed with the moments of all pictures of its worst run. A step with `rest` presses nothing: it counts pictures for so many seconds.

## What has been measured

**Console mode** has its steps in `bench/ui/console.json`: open it on the home screen first. `bench/consoleperf.py` goes further: every screen, with a library of 300 games, from Qt's own log, also without KWin ([D-454](decisions.md#d-454), [record](../evidence/console-mode/README.md)).

The tool and its limits were tried on the desktop of the pinned base in a container (Plasma 6.8.4, no graphics card; UNIT). The lab case `the-look-answers-at-once` runs the same steps on the whole system in a VM.
It passed there with the candidate of version 0.9.0 (23 of 23 checks, VIRTUAL, [output](../evidence/M4/0.9.0/cases/the-look-answers-at-once.txt)).

Two steps of the desktop have numbers of their own, both since E-1100. *Close* counts 150 ms as movement: the menu and the panel fade in that time. About 100 ms later KWin draws once more, and nothing on the
screen changes with it (pictures from 200, 260 and 500 ms after the key are the same), so the pause before that is no hitch. *All windows* may take 250 ms where the processor draws: it is KWin's own screen, which
makes a picture of every window when it opens, and TGOS doesn't change it. In the container it takes 142 ms, in a VM 109. On a graphics card it has the same limit as every other step.

## What only a real graphics card can show

Whether every picture comes in time at 60, 144 or 240 Hz, how the glass behind the bar costs a small graphics card, and what a game in the background does to all of it. These runs are part of
[the tests on real hardware](physical-validation.md) and have not been done **[UNTESTED]**.
