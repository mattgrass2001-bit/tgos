# Independent review of three upstream fixes (2026-12-22)

Everything here was run in the lab without a graphics card, a monitor or Bluetooth hardware. Nothing was sent
anywhere. Only public sources were read. Scratch files and logs are under `up/review/`.

No blocker was found in any of the three code changes. The KWin patch introduces a one-pixel regression with two
outputs and should be changed.

## 1. Mesa: mesa-amdgpu-cs-retry.diff

### Should fix

**M1. The second starts before the first attempt.** `amdgpu_cs.cpp:1364` (patched source).
`abs_timeout_ns` is taken before the first ioctl. If that ioctl itself blocks for more than a second and then returns
`-ENOMEM`, nothing is retried and the program aborts as before.
Test: a copy of `fail.c` that sleeps inside the failing ioctl (`review/slow/`), one failure, patched Mesa:

    sleep 0 ms    -> exit status 0
    sleep 500 ms  -> exit status 0
    sleep 1100 ms -> "The CS has been rejected ... (-12)", exit status 134 (SIGABRT)

Whether the real ioctl ever blocks that long under memory pressure was not checked. RADV has the same order.
Suggestion: take the time at the first `-ENOMEM` (`if (r == -ENOMEM) { if (!abs_timeout_ns) abs_timeout_ns = ...; sleep }`).

**M2. Two broken links in the notes.** `python3 -I tools/linkcheck.py . docs/upstream/mesa-enomem-retry.md`:
missing anchor `README.md#what-each-project-says-about-ai`, and missing file
`evidence/upstream-bugs-2026-12-21/README.md` (`#mesa`). So the Mesa AI rule the notes rely on has no source yet.

### Nits

- **M3. The wait is per context, not per process.** All contexts share one submission thread
  (`amdgpu_winsys.c:558`, `util_queue_init(..., 8, 1, ...)`). Five robust contexts under a permanent shortage:
  1001 ms each, about 5 s in total; unpatched about 0 ms (`review/slow/multi-inst.log`, `multi-inst-base.log`).
  The notes say "up to one second". Say "up to one second per context".
- **M4.** The comment inside the loop still explains the retry only with GDS. Add a line about memory pressure.

### Held up

- Units and helpers: nanoseconds for the deadline, microseconds for `os_time_sleep(1000)`; `util/os_time.h` was already
  included. The loop has the same limit, sleep and comparison as `radv_amdgpu_cs.c:1936-1945`.
- `bo_fence_lock` is released before the ioctl, so it is not held while sleeping.
- User queues do not use this loop, and are off unless `AMD_USERQ=1` (`ac_gpu_info.c:1575`).
- No-op contexts: only GFX reaches the ioctl; the others skip it.
- `matrix.sh` run again on both builds: same outcomes as the notes' table for main with and without the change
  (`review/mesa-patched.log`, `mesa-base.log`). The 25.2.8 and Fedora rows were not run again.
- History: the raw files at 25.3.3 to 25.3.6 retry without limit; 26.0.0-rc1, 26.0.0 and 26.3.2 only with
  `allocated_oa`. Commit `0724428d5504` says "It's not needed otherwise". GitLab's API gives MR 38798 as merged on
  2025-12-05. Issue #16098 does say "This is not a regression in Mesa".
- "No open merge request": two title/description searches (ENOMEM, "not enough memory for command") found nothing
  related. That is weak evidence.

## 2. KWin: kwin-x11-desktop-size.diff

### Should fix

**K1. Regression of one pixel with two outputs of different scale.** `workspace.cpp:2470`, `:2486`,
`x11window.cpp:3791-3808`. The patch unites the outputs in logical coordinates and rounds once. Xwayland gets position
and size rounded separately for each output (`xdgoutput_v1.cpp:179`, `:187`). Seen live with two 3840x2160 outputs
(`review/kw/mix-patched.log`, `mix-unpatched.log`), window spanning both monitors:

    scales 1.65 / 1.3, second at x=2327: X screen 8714x2742; unpatched 8714x2742; patched 8713x2742
    scales 1.45 / 1.1, second at x=2648: X screen 8902x2847; unpatched 8902x2848; patched 8901x2847

Desktop geometry and work area are one pixel short in the same cases. A calculation over 7 modes, 41 scales and
side-by-side layouts gives a mismatch in 9.5 % of the layouts (`review/union.py`).
Suggestion, built and tried in a private copy (`review/kwin684`): unite `Xcb::toXNative(output->geometryF())` per
output; use that for the desktop size, the guard window and the unobstructed work area; return
`Xcb::fromXNative(total)` from `fullscreenMonitorsArea()`. Result: 8902, 8714 and 12289 all equal the X screen
(`review/kw/mix-alt.log`), testX11Window 196 passed and the same 2 failures as unpatched, testXinerama 3 passed.
Add a two-output row to the new test; the present test has one output and cannot see this.

**K2. The patch as written for master was never fully compiled.** The build is v6.8.4. We could check only
`workspace.cpp` of master (`-fsyntax-only` with 6.8.4's generated headers: no errors). Master's `x11window.cpp` does not
compile here, with errors in `decoratedwindow.h` (probably a KDecoration that is too old). Say so wherever the patch
is described.

### Nits

- **K3. More property changes for X11 clients.** `updateX11DesktopArea()` runs up to three times per output change and
  writes unchanged values. `xprop -spy -root`: screen off and on gives 12 changes (unpatched 3), one rescale 6
  (unpatched 2). The call in `desktopResized()` also sends the old work area before `rearrange()` computes the new one.
  Suggestion: remember the last values and write only on a change. Whether any client minds was not checked.
- **K4.** `workspace.cpp:449` still creates the guard window from the rounded `geometry()`; it is corrected a few lines
  later.

### Held up

- The bug itself: at 2.2 and 1.85 the patched KWin gives 3840x2160 for desktop, work area and fullscreen with monitors.
  Unpatched at 2.2 gives 3839x2160 for the window, and 1745x982 for the desktop right after the change.
- Two outputs, vertical offset, first output not at the origin, 2.2 next to 1: equal to the X screen apart from K1.
- Three virtual desktops (KWin tells X11 about one), rescale with them, Xwayland killed with SIGKILL and restarted,
  rescale after that: right each time. Unpatched loses the work area after the restart (`review/kw/three-*.log`).
- `XwaylandClientsScale=false`, and switching it on and off while running: right (`review/kw/off-*.log`).
- Work area before the first `rearrange()`: skipped while empty. `m_workArea` was already a `RectF`.
- Re-entrancy: by reading, nothing connected to `xwaylandScaleChanged` calls back into `updateXwaylandScale()`.
- X11 disabled: `workspace.cpp` with `KWIN_BUILD_X11=0` gives errors only in the pre-generated moc file. No real build.
- Struts: this KWin takes struts only from layer-shell windows, not from X11 docks. Read, not run.
- New test run again: 10 passed. The logs show it failing on the old code, and failing on the fullscreen part alone.
- The failures in testOutputChanges (5), testRandrEmulation (2) and testXwaylandServerRestart (1) are in the unpatched
  logs too. testXwaylandServerRestart therefore proves nothing here; our kill test covers that case.

## 3. Kernel: 0001-Bluetooth-HIDP-...patch

The code change is right. The findings are about the commit message and the kit.

### Should fix

**H1. "uhid, which BlueZ uses by default" holds only since BlueZ 5.73.** Upstream `profiles/input/device.c`:
5.72 has `uhid_enabled = false`, 5.73 has `true`; `input.conf` says the same from 5.55 to 5.72. The patch asks for
stable, and systems with an older BlueZ use HIDP by default, so the message undersells it.
Suggestion: "which BlueZ uses by default since 5.73", and "(the default before that, or UserspaceHID=false)".

**H2. The quoted log line is from the virtual test, not from a gamepad.** `(15 vs 14)` comes from the kit's own
descriptor. The only such message in bug 221449 is `(16 vs 15)`. The message presents it as a gamepad's. The kit's
comment (`hidp.c`, "15-byte report 1 (16 with the id), like the pads in kernel bug 221449") is off by one for the same
reason. Suggestion: say the line is from the QEMU test, and correct the comment.

### Nits

- **H3.** checkpatch reports a missing Signed-off-by, which only the human sender may add.
- **H4.** Short answers to GET_REPORT are still rejected: `__hid_request()` (`hid-core.c:2037`) passes the answer's
  length as the buffer size. This affects every transport and is outside this patch.

### Held up

- Buffer size: `input_buf` is `u8[HID_MAX_BUFFER_SIZE]`; hid-core limits a numbered report to that size minus one, so
  the padding ends inside the buffer.
- It is the only `hid_input_report()` call in `net/bluetooth/hidp`. The boot-protocol path (`hidp_input_report()`) is
  separate and unchanged.
- Kit run again: unpatched 60/0/0 events, patched 60/60/60 (`review/hidp/`).
- Stale bytes, with our own variant (`review/stale/`): all buttons down, then a report of 5 bytes, or of the id alone:
  all 16 buttons go up, so old bytes are not reused. An empty payload, an unknown id and a 600-byte report did no harm.
  The kernel was built without KASAN, so a silent overrun would not have been reported.
- Fixes tag: the commit exists, with that title; the uhid fix uses the same tag.
- Stable: 5.15.y, 6.1.y, 6.6.y, 6.12.y, 6.18.y and 7.0.y to 7.3.y already have `hid_safe_input_report()`. 5.15.y, 6.12.y
  and 6.18.y have the same call and buffer in HIDP. No prerequisite needs naming. No stable tree was built.

## Not checked

- Anything on real hardware: a full graphics card, a real monitor layout, a real gamepad.
- Wine or Proton itself against the patched KWin; only the kit's imitation of its requests.
- Layer-shell panels at fractional scales, and a full KWin build of master or without X11.
- Whether a HIDP fix is already on the linux-bluetooth list: lore.kernel.org answered 403.
