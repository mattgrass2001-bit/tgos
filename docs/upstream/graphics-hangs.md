# After a hang of the graphics card: one small patch for the kernel, and notes for amdgpu, KWin and Bazzite

**Status: drafts, not sent.** Found while reading for E-580 and E-581 ([record](../../evidence/fixes/graphics-hangs/README.md)). A web search on 2026-12-23 found no report of the first one; for the others nobody has looked in the trackers.

## 1. Linux, `drivers/tty/sysrq.c`: a reset sequence that is set twice needs twice as many keys

**For:** `linux-input` and the serial and TTY maintainers (`scripts/get_maintainer.pl drivers/tty/sysrq.c` names them). The kernel's rule for help by an AI: `Documentation/process/coding-assistants.rst` ([what it asks for](README.md#what-each-project-says-about-ai)).

`sysrq.reset_seq` can be written while the system runs. At the next key press each keyboard's `sysrq_parse_reset_sequence()` takes the new keys over. It sets `reset_seq_cnt` to 0, but not `reset_seq_len`, which it then counts up again. With
`echo 29,56,111 >reset_seq` written twice, and keys pressed in between, `reset_seq_len` is 6 while only 3 keys can be pressed, so the comparison in `sysrq_detect_reset_sequence()` never becomes true. The keys of the older sequence also stay in `reset_keybit`.

**Seen:** VIRTUAL, Linux 7.3.9 in QEMU, `lab/cloud/crash-lab.sh`, case `keys`, start 4 ([log](../../evidence/fixes/graphics-hangs/keys.log)). The same lines are on `master` (read on 2026-12-23). The code came with commit 154b7a489a5b ("Input: sysrq - allow specifying alternate reset sequence").

```diff
--- a/drivers/tty/sysrq.c
+++ b/drivers/tty/sysrq.c
@@ static void sysrq_parse_reset_sequence(struct sysrq_state *state)
 	int i;
 	unsigned short key;
 
 	state->reset_seq_cnt = 0;
+	state->reset_seq_len = 0;
+	bitmap_zero(state->reset_keybit, KEY_CNT);
 
 	for (i = 0; i < sysrq_reset_seq_len; i++) {
```

The change was not built and not tried. TGOS does not need it: its unit writes the keys once ([D-290](../decisions.md#d-290)).

**In the same file, without a patch yet: the count goes wrong after Alt+SysRq.** `sysrq_detect_reset_sequence()` runs only while no SysRq combination is active, also when `kernel.sysrq` allows none of them. With Ctrl, Alt and Delete as the keys: Ctrl, Alt and PrtSc down, then Ctrl up before Alt. The release of Ctrl is not
counted, so `reset_seq_cnt` stays one too high. If Ctrl and Alt are then held for the time that is set, the PC restarts without Delete; after any other key `reset_canceled` is set, and is cleared only when the count reaches 0, which it no longer does, so the keys are dead until the next start. Seen (VIRTUAL, Linux 7.3.9 in QEMU):
`lab/cloud/crash-lab.sh`, case `keys`, starts 5 and 6 ([log](../../evidence/fixes/graphics-hangs/keys.log)). A repair would count the keys anew from `key_down` when the SysRq mode ends.

## 2. amdgpu: two places that can leave a repaired or a broken card unusable

**For:** [drm/amd](https://gitlab.freedesktop.org/drm/amd/-/issues), read by a person: its site asks automated readers to stay away. Read in 7.3.9, **not seen on a card**; without a card and a log of it these are questions, not reports.

- **`accel_working` stays false.** When the test of the first graphics ring fails once after a restart of the card, `amdgpu_ib_ring_tests()` sets `adev->accel_working = false` (`amdgpu_ib.c`, about line 521). The restart is then tried again. If it works, the log says `GPU reset(N) succeeded!` and the desktop is told so, but we found
  no place outside the driver's start that sets the value to true again, and `amdgpu_cs.c` refuses every submission while it is false.
- **`dc_lock` stays held.** During a restart of the card `dm_suspend()` takes `dm->dc_lock` and returns with it; `dm_resume()` gives it back (`amdgpu_dm.c`, about line 1579). If a step between the two fails, nobody seems to give it back. The next try, and the shutdown, would then wait for ever.

## 3. KWin: the message about the restarted card can name the program

**For:** a person who writes to KDE in their own words; KWin takes no text and no request from an AI. Facts only.

- `src/core/gpumanager.cpp` of 6.8.4 shows "Graphics card … was reset" and has a note to add the program's name "once we can get that information". The kernel's event has had it for a while: `PID=` and `TASK=` stand beside `WEDGED=` (`drivers/gpu/drm/drm_drv.c`, `drm_dev_wedged_event()`), and amdgpu fills both. `TASK` is the name of a thread, cut to 15 characters.
- While a program fills the screen, Plasma keeps the message back (Do Not Disturb), and does not show it later. That is the moment for which it is made.

## 4. Bazzite: `80-gpu-reset.rules` cannot match

**For:** [ublue-os/bazzite](https://github.com/ublue-os/bazzite/issues). Facts only; look at the project's rule for AI first.

The rule waits for `ENV{RESET}=="1"` on `/dev/dri/card0`. amdgpu, xe and NVIDIA's driver send no `RESET`; i915 sends it only for a restart of the whole unit, and without `PID`, so that the first line would run `kill -9` without a number, and without `FLAGS`, which the second line asks for. `card0` is usually the firmware's first picture (simpledrm), and the real card is `card1`. The second line restarts sddm, which Bazzite 45
no longer has. The kernel's present event is `WEDGED=`.
