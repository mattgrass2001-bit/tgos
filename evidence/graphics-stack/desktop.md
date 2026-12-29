# TGOS's own desktop: the look, its effects, the bar and the notices: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This was read on 2026-12-28 against Bazzite 45.20261221 with Mesa 26.3.2, which was the base of `dev` then. Since [E-1105](../fixes/base-45.20261228/README.md) `dev` stands on Bazzite 45.20261228. Among the packages read for the graphics path, the two bases differ only in Mesa (26.3.3, twelve packages for x86_64 and i686) and cardwire (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. KWin and Plasma, which this file is about, are the same packages in both bases. The runs below used the base that was read, with the software drawing of its Mesa 26.3.2, and were not repeated on the new one. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the present versions.

**The files of the runs.** A line that says MEASURED comes from a container without a graphics card. The runs of the desktop there had KWin 6.8.4 with its virtual output (1920x1080, scale 1), software drawing and automated input; the two simulations of DESK-04 and DESK-05 started no desktop. The scripts and what they printed are in the folder `desktop/` beside this file. [session.sh](desktop/session.sh) starts KWin and Plasma's shell and holds the helpers: [dump.js](desktop/dump.js) lists the windows, [fake.py](desktop/fake.py) moves the pointer and presses keys, [shot.py](desktop/shot.py) takes a picture, and [shim.c](desktop/shim.c) stands in for a kernel device that the container lacks. The test window is the repository's `bench/tgosbench/wlframes.py`. The cases and their logs are linked where a finding uses them. Not kept: `enter.sh`, the script that set the container up from the unpacked base and applied the look with `packaging/look/install.sh` (`session.sh` names it as its starter; it was a changed copy of `evidence/edge-case-rounds/plasma-without-a-vm/enter.sh`), and the two simulations of DESK-04 and DESK-05, because they name folders of the machine they ran on; the complete logs of the runs (1 to 5 MB each), KWin's and the shell's own logs, and the pictures.

## Summary of the first reading

TGOS's desktop is Plasma 6.8.4 with its own bar, panels, notices, five scripted KWin effects and a window frame. By KWin's source and by a run in this container, almost nothing of it touches a full-screen game at rest: the effects end by themselves, the frame has no part in full-screen windows, the bar lies below the game, and ordinary notices are held back. In the run (KWin 6.8.4 with a virtual output, the look applied, software drawing) KWin made 1 picture in 30 s behind a still full-screen window, and no effect stayed active. The main gap is that no test or measurement in TGOS checks direct scanout, or that the desktop is silent behind a game. Two events do cost something. Any window over the game (urgent notice, volume message) ends direct scanout while it stands there, and three urgent notices of TGOS stay until somebody closes them. Any window or bar part that keeps drawing behind the game still makes KWin do passes: 298 in 10 s for a completely covered 30 Hz window. The bar's endless "connecting" mark can be such a part, though that was not run. `tgos-controller-activity` wakes at every controller report at normal priority, about 250 times a second at 250 reports/s; a pause of 0.25 s cut that to 4 in a simulation. Nothing here explains large stutter, and the expected gains are small. No graphics card, scanout, VRR, tearing or HDR was available, so every statement about scanout comes from the source and was not seen.

## Summary of the second reading

Twelve findings checked: 5 confirmed (DESK-01, 04, 05, 08, 09) and 7 partly right; none is refuted as a whole. The main result holds: by KWin's source, and in our own run, the look leaves a resting full-screen window alone (0 pictures in 20 s, no active effect).

Corrections that matter:
- DESK-02: the action as written would put a time limit on "TGOS can't save your files right now". That is an ongoing loss of data and must stay on screen.
- DESK-03 is stronger than reported. We ran the look's own Busy mark behind a still full-screen window. KWin made 601 pictures in 10 s, the full 60 Hz of the virtual output, exactly as many as when the mark was visible.
- DESK-06 and DESK-07: once KWin commit d9c2c75e is taken in, a game that goes full screen is composited for at least 1 s, not about 200 ms.
- DESK-10 and DESK-11 cite the wrong file for a true fact.
- DESK-12 is mostly covered already by evidence/look-windows/README.md.

Missed by the first reader:
- TGOS's optional software-cursor tweak ends direct scanout whenever KWin's pointer is visible, and its text names only battery life.
- TGOS lengthens the bar's endless "starting" ring from 5 s to 20 s, which falls into a game's start.
- A game that loses the focus on its own screen drops below the bar and loses tearing and automatic Adaptive Sync.

Nothing in this layer explains stutter in nearly every game. Everything about scanout, Adaptive Sync, tearing and HDR comes from the source; our run had a virtual output, software drawing, 1920x1080 at scale 1, and Breeze's frame instead of TGOS's.

## Findings

### DESK-01: No test or measurement shows whether a full-screen game is scanned out directly, or whether the desktop is silent behind it

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `bench/uiperf.py` with `bench/ui/desktop.json` (press to picture, gaps, at most 12 pictures in 10 s on the resting desktop), `bench/noticeperf.py`, `packaging/look/try-windows.py` and `bench/gameperf.py`. None has a check for scanout or for repaints behind a full-screen window.
- **Sources:**
  - READ: docs/interface-performance.md and bench/uiperf.py: the rest check looks at the desktop, not behind a full-screen window; what a game in the background does is marked as not done
  - READ: bench/tgosbench/wlframes.py records wp_presentation flags but draws from shared memory (wl_shm), so its own window can never be scanned out
  - READ: evidence/edge-case-rounds/round-4-interface.md, UI-69: proposes the test 'activeEffects is empty, only the desktop and the bar are left; real PC: direct scanout in KWin's debug console'; no such test was found in the repository
  - READ: KWin v6.8.4 src/scene/workspacescene.cpp:417: one active effect that blocks scanout takes it from every window
  - MEASURED in this container (the case [case2.sh](desktop/case2.sh), which takes its helpers from the head of [case.sh](desktop/case.sh); results in [out-notices/case.log](desktop/out-notices/case.log)): the container half of the test works. Still full-screen window for 30 s: 1 picture, activeEffects empty
- **Upstream:** Nothing newer needed. KWin 6.8.4 already offers the `activeEffects` property, the performance list (KWIN_LOG_PERFORMANCE_DATA), the `showcompositing` effect and the zero-copy presentation flag.
- **Applies to:** All hardware. Applies to the development PC, where a change that takes scanout away would go unnoticed.
- **Expected effect:** No direct effect on frame times. It makes a loss of scanout visible, and it is needed to judge the HDR scanout problem (KDE bug 527628, not read here; see KWIN-04 in [kwin.md](kwin.md)) and every later change to the look.
- **Proposed step:** 1. Add a case to the interface test: use every panel, open a still full-screen window, then require that `activeEffects` is empty, no window lies above layer 5, and KWin makes at most 3 pictures in 30 s. 2. For the PC, add a scanout check to the measurement guide: KWin's `showcompositing` effect (it does not itself block scanout) or a test window with a dmabuf that reads the zero-copy flag (0x8).
- **Measurement:** Container: the case above runs with `kwin_wayland --virtual`; prove it by adding an effect that uses set() and seeing the test fail. PC with a graphics card: a full-screen game with HDR on and off, showcompositing on, no restart needed.
- **Security:** none
- **Correction by the second reader:** Two existing checks should be named. The lab case `the-windows-of-the-look` checks that a full-screen window has no frame. evidence/look-windows/README.md (line 25) already says that the hand-over to the graphics card was read in the source and not seen. The gap itself is real.
- **The second reader on the step:** Sound and harmless to the security design. A virtual output can show active effects, windows above the game and repaints, but not scanout, so the container half must not be reported as a scanout test. showcompositing draws its boxes only on composited pictures, so on a PC missing boxes mean scanout. With HDR on, the known loss of scanout (KDE bug 527628; KWIN-04 in `kwin.md`) makes the result 'composited' whatever the look does, so the PC run needs HDR off as the control.
- **What the second reader opened:**
  - docs/interface-performance.md: the rest check counts pictures on the desktop (at most 12 in 10 s); its last section says what a game in the background does is not done, [UNTESTED]
  - bench/ui/desktop.json: the last step 'at rest after all of it' has no full-screen window
  - bench/tgosbench/wlframes.py:3 and :144: buffers are wl_shm; KWin v6.8.4 workspacescene.cpp isCandidate() needs dmabufAttributes, so this window can never be scanned out
  - lab/edge-cases.py:8839 and packaging/look/try-windows.py:82: activeEffects is used only to see that a motion runs, never that the list is empty afterward
  - KWin v6.8.4 workspacescene.cpp:417, showcompositing.cpp:35 (does not block scanout), itemrenderer_opengl.cpp:542-555 (its boxes are painted by the compositing renderer only)
  - Own run (the case [second-reading/case4.sh](desktop/second-reading/case4.sh), what it printed in [second-reading/case.log](desktop/second-reading/case.log)): 0 pictures in 20 s behind a still full-screen window, activeEffects empty

### DESK-02: Urgent notices sent by tgos-show-notice stay over the game until closed, and the game is composited for that time

- **Kind:** a cost that TGOS itself adds. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** `image/files/usr/libexec/tgos/tgos-show-notice --urgency=critical`, used by tgos-twin-disk:23, tgos-keyboard-notice:22 and tgos-disk-health:459. Notices from `src/tgos/dashboard/notice.py` already turn into ordinary ones after their time (`calm`, lines 383-397).
- **Sources:**
  - READ: plasma-workspace v6.8.4 libnotificationmanager/notification.cpp:560-564: a critical notice has no time limit
  - READ: src/tgos/dashboard/notice.py:383-397: calm() replaces an urgent notice by an ordinary one, with exactly this reason; tgos-show-notice has no such step
  - READ: KWin v6.8.4 src/scene/workspacescene.cpp:365-374, src/backends/drm/drm_output.cpp:368-380, src/compositor.cpp:930: a window above the game that is not a dmabuf surface needs the composited scene, and release versions do not use overlay planes
  - MEASURED in this container (`out-notices/case.log`): an urgent notice with --expire-time=4000 was on layer 7 above the full-screen window (layer 5) and was still there at the end of the run, more than 30 s later
  - INFERRED: on a graphics card the game loses direct scanout for this whole time
- **Upstream:** Overlay planes stay off for AMD in release versions on origin/master too (drm_output.cpp:375-387). No change to the time limit of critical notices was found among the commit titles for libnotificationmanager and applets/notifications since v6.8.4 on master.
- **Applies to:** All hardware, when one of these rare events happens during a game. Applies to the development PC. With HDR on and KWin 6.8.4 the game may already be composited (KDE bug 527628); then the notice changes little.
- **Expected effect:** While the notice stands there, each picture costs one more copy, and with it some latency and graphics time. The size is unknown. Rare, so small overall.
- **Proposed step:** Give tgos-show-notice the same step as notice.py: after a set time, replace the urgent notice by an ordinary one with the same id, so that it stays in the history. Keep the failing-disk notice (STAYS, notice.py:640) as it is.
- **Measurement:** Container: `case2.sh` shows the notice window; after the change it must be gone after its time and still be in the history. PC: frame times with bench/gameperf.py with and without a test notice, showcompositing on.
- **Security:** The keyboard notice is a security message. It must still appear at once and stay in the history; only its time on the screen would end. Have a second reader check that no security notice becomes easier to miss.
- **Correction by the second reader:** The mechanism is right, but the three callers are not alike. The one in tgos-disk-health says that nothing is being saved anymore. It is the same kind of notice as the one with STAYS at notice.py:640, which the finding wants to keep. It is also the only one of the three that naturally starts in the middle of a game. The twin-disk notice comes at login and the keyboard notice at the unlocking, so they stand over a game only if the person starts or returns to it without closing them. The benefit for games is therefore smaller than the finding suggests.
- **The second reader on the step:** Not safe as written. Leave the read-only-disk notice without a time limit. For the twin-disk and keyboard notices a time limit is possible, but the keyboard notice is the security message of D-303, so it needs a long time, an entry in the history and a review. The replacement also has to remember the notice's id in a program that ends today after notify-send. Low priority. The container can show the notice leaving the screen; only a PC can show the cost.
- **What the second reader opened:**
  - plasma-workspace v6.8.4 libnotificationmanager/notification.cpp, setUrgency(): critical urgency sets timeout = 0
  - src/tgos/dashboard/notice.py:382-388 calm() and :399, used only when the notice is urgent and has a time
  - image/files/usr/libexec/tgos/tgos-show-notice: ends in notify-send, no later replacement
  - tgos-disk-health, tell_read_only() (around line 459): the text is 'TGOS can't save your files right now ... What you do now isn't saved. Restart the PC now'
  - tgos-twin-disk: runs at each login; tgos-keyboard-notice: runs when the file written at the unlocking changes, and at login
  - KWin v6.8.4 drm_output.cpp recommendsOverlayUse() false in releases; compositor.cpp:930; the same in origin/master
  - Own run (`second-reading/case.log`): an urgent notice with --expire-time=4000 was still on layer 7 after 30 s

### DESK-03: KWin makes passes for windows and bar parts that nobody can see behind a full-screen game

- **Kind:** a cost that TGOS itself adds. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** KWin 6.8.4 without a check for covered items when a repaint is asked for. TGOS adds endless animations that run while `visible`: Busy.qml:12 and Skeleton.qml:12 (packaging/look/files/usr/lib64/qt6/qml/org/tgos/look), Endless.qml:13 (org/tgos/notices). In the bar, Busy shows while the network connects (org.kde.plasma.volume main.qml:287).
- **Sources:**
  - READ: KWin v6.8.4 src/scene/item.cpp:444 (scheduleRepaintInternal): no check whether the item is covered
  - READ: KWin v6.8.4 src/core/renderloop.cpp:291-303: with VRR or tearing, repaints of other items wait 33 ms and the game's own next repaint cancels the wait; with plain VSync there is no such wait
  - MEASURED in this container (`out-notices/case.log`): a small window with 30 pictures/s caused 311 pictures in 10 s when seen and 298 when completely covered by a still full-screen window; KWin used 650 ms and 280 ms of processor time
  - INFERRED: a Wi-Fi connection that keeps reconnecting makes the bar draw at the refresh rate behind the game. The mark itself was not run
- **Upstream:** No commit was found by title on Plasma/6.8 or master that stops repaints of covered items. 5745d8f3f6 (Plasma/6.8, 2026-12-18) sends frame callbacks only from the primary view. 236d914dfb (master, 2026-10-14) limits the VRR repaint driver to one item. Neither is in 6.8.4.
- **Applies to:** All hardware with plain VSync. On the development PC only when VRR and tearing are both off for the game, or the game draws fewer than 30 pictures/s; with either on, KWin's own wait protects the game.
- **Expected effect:** Small: some processor time and additional passes. Could disturb evenness under plain VSync at 240 Hz; not shown.
- **Proposed step:** First measure on a PC. If it counts, stop the endless marks in the bar while a full-screen window is active on that screen, or let the connecting mark in the bar stand still after a few seconds.
- **Measurement:** Container: hold the network sign at 'connecting', open a still full-screen window, count KWin's pictures in 10 s (expected near the refresh rate, 0 after a change). PC: bench/gameperf.py with VSync, VRR off, with and without a small covered window that draws all the time.
- **Security:** none
- **Correction by the second reader:** The part marked INFERRED is now measured for the mark itself: it runs at the full refresh rate behind the full-screen window. It was measured in a window of its own, not in the bar with a real network. 'Could disturb evenness under plain VSync' can be made more exact (INFERRED). KWin plans at least about 4 ms before the refresh: a 2 ms floor, 1 ms, and a safety margin of 1 ms or more. A refresh at 240 Hz lasts 4.17 ms. A pass started for a hidden item can use up a refresh before the game's picture arrives, and that picture then waits for the next one. 236d914dfb was written on 2026-10-14 but landed on master on 2026-12-09. The finding also misses the bar's starting ring (see 'What the second reader found in addition').
- **The second reader on the step:** Sound. Measuring first is right, and VSync with Adaptive Sync and tearing off is the right case. The simplest repair is in TGOS's own QML: stop the endless rotation after some seconds, or while a full-screen window is active on that screen. The container can prove the repair, because the picture count must fall from about 600 to about 0 in 10 s. No security effect.
- **What the second reader opened:**
  - KWin v6.8.4 src/scene/item.cpp scheduleRepaintInternal(): asks each view for a repaint without looking whether the item is covered
  - KWin v6.8.4 src/core/renderloop.cpp:291-303 and repaintDriver(): the 33 ms wait exists only with VRR or tearing and an active window with at least 30 pictures/s
  - Busy.qml:12, Skeleton.qml:12, Endless.qml:13; org.kde.plasma.volume main.qml:287; also org.kde.plasma.systemtray Entry.qml:219 (any tray applet that says it is busy)
  - 5745d8f3f6, 236d914dfb, 931504e93d: all exist, none is in v6.8.4; Fedora's 6.8.4-3 carries only 610e4f3b (fedora-kwin spec, Patch0)
  - Own run (`second-reading/case4.sh` and `second-reading/case.log`; the applet that it shows is [main.qml](desktop/second-reading/main.qml) with [metadata.json](desktop/second-reading/metadata.json), which lay in `applet/contents/ui/` and `applet/` during the run): the look's Busy mark in a plasmawindowed window made 601 pictures in 10 s when seen and 601 when completely covered by a still full-screen window; while covered, KWin used 570 ms and the window's program 1850 ms of processor time (software drawing)

### DESK-04: tgos-controller-activity wakes at every controller report, at normal priority, for one call in 5 s

- **Kind:** a cost that TGOS itself adds. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `image/files/usr/libexec/tgos/tgos-controller-activity`: select() on all controllers, POKE_SECONDS = 5, SCAN_SECONDS = 3. The unit tgos-controller-activity.service has CPUQuota=20% and no Nice.
- **Sources:**
  - READ: tgos-controller-activity, step() and read(): every readable device is read at once, also while the next call to the desktop is not due yet
  - READ: image/files/usr/lib/systemd/user/tgos-controller-activity.service:30: CPUQuota=20%, no Nice line; tgos-game-watch.service:31-35 has Nice=10 and TimerSlackNSec=500ms
  - MEASURED in this container (a simulation: the program's own Watcher read a pipe that got reports like an event device's, two axes and the end of a report; shared Xeon 2.1 GHz, no kernel cost in it; the script was not kept, what it printed is [controller.txt](desktop/controller.txt)): 125 reports/s: 126 loops/s, 0.61 % of one core; 250/s: 249 loops/s, 0.98 %; 1000/s: 923 loops/s, 2.68 %; 2 calls to the desktop in 10 s each
  - MEASURED the same way with a pause of 0.25 s after each look (a second form of the simulation, which was not kept either; the last two lines of `controller.txt`): 4 loops/s, 0.06 % at 250/s and 0.12 % at 1000/s, the same 2 calls
- **Upstream:** Not an upstream part. Whether newer KWin counts controllers as activity by itself was not looked up.
- **Applies to:** Every PC on which a game is played with a controller. Applies to the development PC only then.
- **Expected effect:** Removes hundreds of wakeups a second during controller play. Effect on frame times probably too small to see on a fast processor; more likely to count on a small or busy one.
- **Proposed step:** After activity was counted, do not look at the controllers again for a short time (0.25 s, or until the next call is due), then read what has come. Add Nice=10 as in tgos-game-watch. Check that a lost-events mark (SYN_DROPPED) after a full kernel buffer still counts rightly.
- **Measurement:** Container: the simulation above as a unit test (loops per second). VM or PC: voluntary context switches of the service while a real controller moves; bench/gameperf.py with the service on and off for frame times.
- **Security:** none. The program reads only controllers and keeps nothing; that does not change.
- **Correction by the second reader:** The pause in the simulation comes after every look, while the action speaks of a pause after counted activity, so the numbers belong to a slightly different change. The simulation uses a pipe, not an evdev device, so it shows neither the kernel's cost nor a lost-events mark. The 1 % and 2.7 % are of one 2.1 GHz server core; nothing shows an effect on frame times.
- **The second reader on the step:** Sound. Once a call is already owed (`pending`), nothing more has to be learned before it is due, so the program can wait until then. When it reads again, old reports in the buffer can count as activity once more. That delays the idle time by one call at most and should be covered by a unit test. The existing tests for button presses, first axis reports and unplugging must still pass. Nice=10 is harmless here. No security effect, provided the checks at opening and the 3 s scan stay as they are.
- **What the second reader opened:**
  - image/files/usr/libexec/tgos/tgos-controller-activity: step() reads every readable device at once; activity() only sets `pending` within the 5 s; run() waits on select()
  - tgos-controller-activity.service: CPUQuota=20%, no Nice; tgos-game-watch.service: Nice=10, TimerSlackNSec=500ms
  - the two scripts of the simulation (not kept) and `controller.txt`: the numbers are as quoted; the program's own Watcher class on a pipe

### DESK-05: tgos-game-memory looks 4 times a second at normal priority while a game runs

- **Kind:** a cost that TGOS itself adds. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** `image/files/usr/libexec/tgos/tgos-game-memory`: EVERY = 2 s, TIMES = 8 (lines 45-46, sleep at line 305). tgos-game-memory.service has no Nice, CPUQuota or TimerSlackNSec line.
- **Sources:**
  - READ: tgos-game-memory:45-46 and 305; the comment gives the reason: systemd writes 'max' again whenever it changes another setting of the game
  - READ: image/files/usr/lib/systemd/user/tgos-game-memory.service: no Nice, no CPUQuota
  - MEASURED in this container (a simulation: the loop of the program's on(), without its first and last lines, on made-up cgroup and /proc files for one game with 40 processes and 25 other apps, no kernel cost in it; the script was not kept, what it printed is [memory.txt](desktop/memory.txt)): 4.0 looks/s, 0.21 % of one core with 95 % of the swap free, 0.45 % with 20 % free
- **Upstream:** Not an upstream part.
- **Applies to:** All hardware while a game runs. Applies to the development PC.
- **Expected effect:** Very small. The service exists to prevent the much larger stalls when memory runs out, so its work must not be cut.
- **Proposed step:** Leave the interval. Measure whether a lowered priority still lets it act in time when memory is short, and only then consider Nice. A lower priority may be wrong here, because it is needed exactly when the PC is busy.
- **Measurement:** VM: the existing memory-shortage case with and without Nice, time until the setting is written. PC: bench/gameperf.py with the service on and off.
- **Security:** none
- **Correction by the second reader:** Nothing is wrong. Worth adding: the program reads no smaps file, so it does not walk the game's page tables, and it covers only games that Steam starts through systemd.
- **The second reader on the step:** Sound: leave it alone. A lower priority could make the program late exactly in the shortage it exists for. This is a 'no action' entry rather than something to improve.
- **What the second reader opened:**
  - image/files/usr/libexec/tgos/tgos-game-memory:45-46 (EVERY 2, TIMES 8) and the loop in on(): sleep EVERY / TIMES, then let() and swap.look()
  - tgos-game-memory.service: no Nice, CPUQuota or TimerSlackNSec
  - mapped() reads /proc/PID/status, not smaps, and only when the swap runs short
  - `memory.txt`: 4.0 looks/s, 0.21 % and 0.45 %

### DESK-06: The volume message is a window over the game, so the game is composited while it is shown

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** Plasma's volume message on KWin's layer 8, faded in and out by TGOS's `fadingpopups` effect (200 ms and 100 ms).
- **Sources:**
  - READ: KWin v6.8.4 src/window.cpp:536 (belongsToLayer): the message layer is above the active full-screen layer
  - READ: KWin v6.8.4 src/scene/workspacescene.cpp:365-374: a window above that is not a dmabuf surface needs the composited scene
  - MEASURED in this container (`out-notices/case.log`): layer 8, 798,657 323x56 over the full-screen window; gone 4 s later with activeEffects empty
  - INFERRED: on a graphics card this means one change from scanout to compositing and one back for each use
- **Upstream:** Overlay planes that could avoid it stay off for AMD in release versions, also on origin/master (drm_output.cpp:375-387).
- **Applies to:** All hardware when the volume or a similar key is pressed during a game. Applies to the development PC.
- **Expected effect:** A short change of the picture's path that the player started. Whether one frame is late at the change is not known.
- **Proposed step:** No change now. Measure the two changes on a PC; if a frame is late, the choice is whether the message should appear over full-screen games at all.
- **Measurement:** PC with a graphics card: bench/gameperf.py while the volume key is pressed every 10 s, compared with a run without, showcompositing on.
- **Security:** none
- **Correction by the second reader:** The facts are right. The cost was not shown and is only plausible, as the finding says. The volume message is KDE's own behavior, not something TGOS adds; TGOS only replaces the fade. While the message shows, tearing and Adaptive Sync are not switched off, because KWin decides both from the active window.
- **The second reader on the step:** Sound: no change without a measurement. A volume key every 10 s with bench/gameperf.py can show a late picture at each change only if the times of the presses are recorded as well. Averages would hide it. HDR must be off, or the game may be composited all the time (KDE bug 527628).
- **What the second reader opened:**
  - KWin v6.8.4 window.cpp belongsToLayer(): OnScreenDisplayLayer is above ActiveLayer
  - KWin v6.8.4 workspacescene.cpp findOverlayCandidates(): a non-dmabuf item above the game sets needsCompositedScene
  - fadingpopups main.js: onScreenDisplay windows fade in over 200 ms and out over 100 ms
  - `out-notices/case.log`: layer 8, 798,657 323x56, gone 4 s later
  - KWin commit d9c2c75e6d, read in full

### DESK-07: The look's effects end by themselves and do not take scanout from a game at rest

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** Five scripted effects in packaging/look/files/usr/share/kwin (scale, squash, maximize, fullscreen, fadingpopups), 100 to 200 ms each; maximize holds an old picture for 500 ms (main.js:73).
- **Sources:**
  - READ: all five use animate() with an end; none uses set()
  - READ: KWin v6.8.4 src/effect/animationeffect.h:194 and src/effect/offscreeneffect.cpp:476: scripted effects do not block scanout for the whole screen; animationeffect.cpp:86: active only while an animation exists
  - READ: KWin v6.8.4 src/effect/animationeffect.cpp:265 and src/scene/workspacescene.cpp:345: only the animated window is held back from scanout, for the length of the motion
  - MEASURED in this container (the longer case `case.sh`, results in [out-1-first-look-applied/case.log](desktop/out-1-first-look-applied/case.log)): activeEffects empty after the key for the start menu was pressed ten times (that the menu opened was not recorded: no window list was taken while it should have been open), and behind a still full-screen window
- **Upstream:** d9c2c75e6d and 0737c03773 (Plasma/6.8 after 6.8.4) correct the search for scanout windows after a size change and with opacity; not in 6.8.4.
- **Applies to:** All hardware, including the development PC.
- **Expected effect:** None at rest. A game that opens or changes to full screen is composited for about 200 ms.
- **Proposed step:** None. Protect it with the test of DESK-01.
- **Measurement:** Container: activeEffects after each motion (done once here). Scanout itself needs a PC.
- **Security:** none
- **Correction by the second reader:** The conclusion holds for KWin 6.8.4. The description of d9c2c75e leaves out the important part: a surface is no scanout candidate until its size has not changed for one second, and this also covers a newly created surface. After TGOS takes that commit, a game that opens or goes full screen is composited for at least about 1 s, not 200 ms. 0737c03773 repairs a wrong picture (an overlay above a see-through window); it is not a performance repair.
- **The second reader on the step:** No action is right. The test of DESK-01 protects it. If the KWin commits are taken over, a scanout check must wait more than one second after the window has its final size, or it will fail for no reason.
- **What the second reader opened:**
  - All five main.js files, read completely: only animate(), retarget() and cancel(); no set()
  - KWin v6.8.4 animationeffect.cpp isActive(), animationeffect.h:194, offscreeneffect.cpp:476 (CrossFadeEffect does not block scanout)
  - maximize main.js:73: CrossFadePrevious from 0 to 0 for 500 ms
  - d9c2c75e6d and 0737c03773: both exist, both only on origin/Plasma/6.8, neither in v6.8.4
  - Own run (`second-reading/case.log`): activeEffects empty behind the full-screen window

### DESK-08: The bar and its panels stand still behind a game, apart from the endless marks of DESK-03

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** The floating bar never hides and lies on layer 3, below an active full-screen window (layer 5). The clock changes once a minute, unless seconds are switched on or the pointer is on it.
- **Sources:**
  - READ: digitalclock main.qml:19-21 (seconds only with showSeconds === 2 or under the pointer); Position.qml:38-41 (1 s, only while the media panel is open); NetworkPage.qml:60 (Wi-Fi scan only while the page is open); org.kde.plasma.volume main.qml:207 (20 s only while 'do not disturb until' is set)
  - MEASURED in this container (`out-notices/case.log`): 0 pictures in 30 s on the resting desktop; 1 picture in 30 s behind a still full-screen window; Plasma's shell used 50 ms of processor time and woke about 81 times in those 30 s
  - MEASURED ([out-first-look-not-applied/case.log](desktop/out-first-look-not-applied/case.log)): the base's shell with Bazzite's look (`com.valve.vapor.desktop`) and without TGOS's woke 116 to 119 times in 60 s. With TGOS's look two runs gave 81 to 162 wake-ups a minute behind the full-screen window ([one](desktop/out-1-first-look-applied/case.log), [the other](desktop/out-notices/case.log)). No difference can be read from these numbers. An earlier form of `case.sh` made this log; it was not kept, and the kept one prints other lines. The first reader judged the log's picture counts not valid; they are used nowhere here
- **Upstream:** Nothing newer needed.
- **Applies to:** All hardware, including the development PC. The run had no network, sound or battery service, so signs driven by those were not exercised.
- **Expected effect:** None to gain.
- **Proposed step:** None. Protect it with the test of DESK-01.
- **Measurement:** Container: pictures in KWin's list behind a still full-screen window (done here).
- **Security:** none
- **Correction by the second reader:** Two more endless parts belong beside DESK-03: a tray applet that reports `busy` (Entry.qml:219) and the task bar's starting ring. The run had no network, sound, battery or tray programs, as the finding says.
- **The second reader on the step:** No action is right. A later test should also run with sound and network services, since those drive the signs in the bar.
- **What the second reader opened:**
  - org.kde.plasma.digitalclock main.qml: `ticking` only with showSeconds === 2, or while pointed at with showSeconds === 1
  - A search for Timer, Infinite and running in all QML of packaging/look: the only repeating timers in the session's shell are Position.qml (1 s, panel open), volume main.qml:207 (20 s, only with 'do not disturb until'), NetworkPage.qml:60 (page open), notices List.qml:22 (list open), and Menu.qml:421 (16 ms, only while a tile is dragged at the edge)
  - Own run (`second-reading/case.log`): 0 pictures in 20 s behind a still full-screen window; Plasma's shell used 20 ms of processor time

### DESK-09: Ordinary notices are held back while a game is full screen

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** Plasma's default `WhenFullscreen` = true, which TGOS keeps; Popup.qml:104 of the TGOS notices follows it.
- **Sources:**
  - READ: plasma-workspace v6.8.4 libnotificationmanager/kcfg/donotdisturbsettings.kcfg: WhenFullscreen, default true
  - READ: packaging/look/.../org.kde.plasma.notifications/contents/ui/Popup.qml:104: only urgent or lifted notices use the critical layer while full screen
  - MEASURED in this container (`out-notices/case.log`): Inhibited was true, and an ordinary notice put no window above the full-screen window
- **Upstream:** Nothing newer needed.
- **Applies to:** All hardware, including the development PC, while the game has the focus and is full screen. A borderless window that is not full screen for KWin is not covered.
- **Expected effect:** None to gain; it already avoids scanout changes.
- **Proposed step:** None.
- **Measurement:** Container: done here.
- **Security:** none
- **The second reader on the step:** No action is right.
- **What the second reader opened:**
  - plasma-workspace v6.8.4 libnotificationmanager/kcfg/donotdisturbsettings.kcfg: WhenFullscreen default true
  - packaging/look org.kde.plasma.notifications Popup.qml: isCritical is set for critical or lifted notices, or for normal ones only when the person has switched the holding back off
  - `out-notices/case.log`: 'held back: b true' and 'no window above the game' after an ordinary notice
  - src/tgos/dashboard/covered.py: covers the case of two screens, where Plasma holds nothing back

### DESK-10: The window frame and rounded corners take no part in a full-screen game

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** The compiled frame org.tgos.frame (packaging/look/build/frame/frame.cpp) with finite 100 ms color changes and no endless timer.
- **Sources:**
  - READ: frame.cpp draws nothing for a full-screen window
  - READ: KWin v6.8.4 src/window.cpp:2698-2731: the corner radius comes from the decoration; src/scene/workspacescene.cpp:346: only a radius that clips the window excludes it from scanout
  - READ: outline.qml is visible only while a window is dragged; the Alt+Tab list is made on demand and removed afterward
- **Upstream:** Nothing newer found.
- **Applies to:** All hardware, including the development PC. A game in a normal window has corners and is composited anyway.
- **Expected effect:** None to gain for full-screen games.
- **Proposed step:** None. The compiled frame was not part of the run here (Breeze's was used), so include it in the test of DESK-01.
- **Measurement:** VM or PC with the finished image: DESK-01's test with the TGOS frame.
- **Security:** none
- **Correction by the second reader:** The conclusion is right, but the first piece of evidence is wrong. frame.cpp has no line about full screen. KWin takes the decoration off, so the frame does not run for that window at all. The case with the compiled frame has also been run already, by the lab case in a VM. That raises the confidence from medium to high for 'no frame on a full-screen window'. Scanout was still not seen.
- **The second reader on the step:** No action is right. Including the finished image's frame in DESK-01's test is useful but not urgent.
- **What the second reader opened:**
  - packaging/look/build/frame/frame.cpp: a search for isFullScreen, fullScreen and isDecorated finds nothing
  - KWin v6.8.4 xdgshellwindow.cpp:1404: preferredDecorationMode() is None for a full-screen window; configureDecoration() then clears it; x11window.cpp updateDecoration() destroys it in the same case
  - KWin v6.8.4 window.cpp updateDecorationBorderRadius(): an undecorated window has no radius
  - evidence/look-windows/README.md line 24, and lab/edge-cases.py ('over the whole screen a window has no frame'), which its README says ran in a VM

### DESK-11: The busy pointer and shake-to-find effects, which would block scanout while active, are already off

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** packaging/look/install.sh writes shakecursorEnabled=false to kwinrc and BusyCursor=false to klaunchrc.
- **Sources:**
  - READ: KWin v6.8.4 src/effect/effect.cpp:535: an effect blocks scanout unless it says otherwise; startupfeedback, shakecursor, zoom and the screen-edge glow do not say otherwise
  - READ: packaging/look/install.sh, the kwinrc and klaunchrc lines
  - MEASURED in this container (`out-1-first-look-applied/case.log`): shakecursor is not in loadedEffects
- **Upstream:** Nothing newer found.
- **Applies to:** All hardware, including the development PC.
- **Expected effect:** None to gain. Before, a quick mouse movement in a game that shows the desktop's pointer could have ended scanout for a moment (INFERRED).
- **Proposed step:** None. Zoom and the screen-edge glow remain and work only when a person uses them.
- **Measurement:** Container: loadedEffects (done here).
- **Security:** none
- **Correction by the second reader:** The state is right, but the source is wrong: BusyCursor=false comes from the shipped file etc/xdg/klaunchrc, not from install.sh. The same file raises the time of the bar's starting ring to 20 s, which the finding did not notice.
- **The second reader on the step:** No action is right. Both are system defaults, so a person's own setting still wins.
- **What the second reader opened:**
  - packaging/look/install.sh:187 writes shakecursorEnabled=false to etc/xdg/kwinrc
  - packaging/look/files/etc/xdg/klaunchrc:7-8 has [FeedbackStyle] BusyCursor=false; install.sh does not mention klaunchrc
  - tests/test_look.py:300-301 checks that file
  - KWin v6.8.4 startupfeedback.cpp: BusyCursor=false gives NoFeedback, and start() returns before m_active is set
  - KWin v6.8.4 effect.cpp:535 and the list of overrides: shakecursor, startupfeedback, zoom and screenedge have none

### DESK-12: UI-69 describes the look as having no KWin effect, which is no longer true

- **Kind:** a fault in a configuration. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** evidence/edge-case-rounds/round-4-interface.md, UI-69: 'Today's look adds no effect and leaves no window behind', with the repair 'keep a test that the look ships no KWin effect'.
- **Sources:**
  - READ: evidence/edge-case-rounds/round-4-interface.md, UI-69
  - READ: packaging/look/files/usr/share/kwin holds five scripted effects at 11779820
- **Upstream:** Not an upstream matter.
- **Applies to:** The documents only; no hardware, so not the development PC.
- **Expected effect:** None on frame times. It keeps the scanout rule usable for whoever changes the effects next.
- **Proposed step:** Do not rewrite the evidence record. Where the current state of UI-69 is kept, say that effects are shipped now and that the rule is: no set() without cancel(), and activeEffects empty at rest. Link the test of DESK-01.
- **Measurement:** None needed; a unit test can search the effects for set() without cancel().
- **Security:** none
- **Correction by the second reader:** UI-69 is a dated record about a part that was still being built, so it is not a wrong setting, although the finding's kind is 'a fault in a configuration'. The current state is already written in evidence/look-windows/README.md. No other document keeps a state for UI-69, so there is nothing to correct there. What is missing is only the test that UI-69 asked for, which is DESK-01.
- **The second reader on the step:** Harmless, but fold it into DESK-01. The rule 'no set() without cancel()' is not complete: a plain animation without an end, or a window left open above the game, does the same harm. The test should look at activeEffects and at the windows above the game, not only search the files for set().
- **What the second reader opened:**
  - evidence/edge-case-rounds/round-4-interface.md, UI-69: the quoted sentences are there
  - packaging/look/files/usr/share/kwin/effects: five main.js files
  - evidence/look-windows/README.md line 25: 'The five motions are KWin's own scripts for windows, replaced by ours, and end after 200 ms'
  - A search for UI-69 in docs, evidence and DEVELOPMENT.md: only the record itself

## What the second reader found in addition

### TGOS's optional software-cursor tweak ends direct scanout whenever KWin's pointer is visible, and its text does not say so

- **Sources:**
  - READ: image/files/usr/libexec/tgos/tgos-tweak, CURSOR: writes KWIN_FORCE_SW_CURSOR=1; the only cost it names is battery life
  - READ: KWin v6.8.4 src/scene/workspacescene.cpp, layerCandidates(): with s_forceSoftwareCursor a visible cursor item sets needsCompositedScene = true and marks its rectangle as occupied
  - READ: docs/linux-annoyances.md:302-307 and docs/decisions.md:1997: battery and power are named, games are not
  - INFERRED: a full-screen game that shows the desktop's pointer is then composited, and each mouse movement asks for a repaint; a game that hides the pointer is not affected
- **Why it matters:** Somebody who turns the tweak on against a flickering pointer gives up the direct path in strategy games, menus and launchers without knowing it. It is off by default, and nothing says that it is on at the development PC.
- **Proposed step:** Add one sentence on games to the tweak's cost text. On the development PC, first check with `systemctl --user show-environment` that the variable is not set.

### TGOS lets the bar's endless starting ring turn for up to 20 s instead of 5 s, which falls into a game's start

- **Sources:**
  - READ: packaging/look/files/etc/xdg/klaunchrc: [TaskbarButtonSettings] Timeout=20
  - READ: plasma-workspace v6.8.4 libtaskmanager/waylandstartuptasksmodel.cpp:134: the default is 5; the entry goes away when the activation finishes or the time is over
  - READ: https://raw.githubusercontent.com/KDE/plasma-desktop/v6.8.4/applets/taskmanager/qml/Task.qml lines 608-609: a BusyIndicator is active while IsStartup
  - MEASURED in this container for the look's similar Busy mark, not for this ring (`second-reading/case.log`): 601 pictures in 10 s while completely covered by a full-screen window
  - INFERRED: when a launched program's window does not end the activation, the ring turns behind the loading game until the 20 s are over
- **Why it matters:** It can make KWin and Plasma's shell draw at the refresh rate behind a game during its first seconds. It is short, and with Adaptive Sync or tearing on, KWin's own wait protects a game that draws at least 30 pictures/s.
- **Proposed step:** Include it in the measurement of DESK-03: start a program whose window never reports back, open a full-screen window over it, and count KWin's pictures. If it counts, stop the ring while a full-screen window is active; keep the 20 s, which have a reason of their own.

### A game that loses the focus on its own screen drops below the bar and loses tearing and automatic Adaptive Sync

- **Sources:**
  - READ: KWin v6.8.4 src/window.cpp:2359-2370, isActiveFullScreen(): true only while the game, one of its own dialogs or a window on another screen is active
  - READ: KWin v6.8.4 src/window.cpp, belongsToLayer(): otherwise the game is in the normal layer, and the bar (a dock) is in the layer above
  - READ: KWin v6.8.4 src/compositor.cpp, composite(): tearing needs the active window to be full screen, and Adaptive Sync with the policy Automatic needs the active window to want it
  - INFERRED: the bar, which never hides, then lies over the game and the game is composited
- **Why it matters:** The start menu, a password question or any window that takes the keyboard changes the picture's path and the presentation mode at once. On a PC with two screens, a click on the other screen ends automatic Adaptive Sync for the game. The development PC has one screen, so there it happens only when something takes the focus.
- **Proposed step:** No change to the look. Let the test of DESK-01 also record the active window and the game's layer, and let a frame recorder (`bench/screenpace.py`, not in `dev` yet) note changes of the presentation mode, so that such a moment is not mistaken for stutter.

### KWin commit d9c2c75e keeps every game off the direct path for one second after its size changes

- **Sources:**
  - READ: git show d9c2c75e6d in the KWin clone: isCandidate() returns false while less than sizeSettleTime (1 s) has passed since the last change of the buffer's or the destination's size; the message says that this also covers newly created surfaces
  - READ: the commit is on origin/Plasma/6.8 and not in v6.8.4
  - READ: the check stands before the rule that lets a full-screen opaque surface through at once, so it applies to full-screen games too
- **Why it matters:** It is one of the repairs on `Plasma/6.8` after v6.8.4 that could be taken as a backport before KWin 6.8.5 (KWIN-03 in [kwin.md](kwin.md) lists them). It helps resized windows, but it lengthens the composited time at each start, change of resolution and change to full screen from about 200 ms to at least 1 s.
- **Proposed step:** Judge the commit with this side effect in mind. On an AMD card with a release version of KWin, overlay planes are off anyway, so its gain there is doubtful; measure before taking it. Any scanout test must wait more than 1 s.

## Not covered by the first reading

- Real direct scanout, planes, VRR, tearing, HDR and blur: the container has only KWin's virtual output with software drawing. All statements about scanout come from the source of KWin v6.8.4.
- In one longer run with the look applied, Plasma's shell stopped answering when an ordinary notice came (`Failed to show notification: Timeout was reached`, and no processor time of the shell afterward; that its main thread was waiting on a futex is reported, not recorded). It did not happen again in the later runs: `case2.sh` once and [case3.sh](desktop/case3.sh) three times with the look and three times without. The later runs were shorter. The cause was not found; the container has no PipeWire and no system bus, so it may be the test setup. Output: `out-1-first-look-applied/case.log` for the run that stopped, `out-notices/case.log` and [case3.txt](desktop/case3.txt) for the later ones. `case3.txt` holds two lines of each of the six runs, picked and numbered by a loop that was not kept; the full output was not kept. In the log of the run that stopped, the line "gone about 2 s after it came" is the script's own text and not an observation: the call for the volume message had failed just before.
- The compiled window frame and widget style were not in the run: they are not in the unpacked base, so the last check of the look's install.sh failed and Breeze's frame was used. What the script printed: [out-notices/install.log](desktop/out-notices/install.log); the longer run and the second reader's run printed the same.
- The bar's endless 'connecting' mark behind a game was read in the code and not run.
- The dashboard window left open behind a game, tray programs of others, and the overlays of Steam and MangoHud were not examined.
- Plasma's own background programs (file indexing, power management, kded) were only listed, not measured.
- Whether a game allocates its pictures anew when it leaves or enters scanout was not established.
- Scale 1.75, 4K and 240 Hz were not tried; the run used 1920x1080 at scale 1.
