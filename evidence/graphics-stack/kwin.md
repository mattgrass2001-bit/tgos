# KWin: composition, direct scanout, tearing, Adaptive Sync, HDR and color: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This file was read on 2026-12-28 against Bazzite 45.20261221 with Mesa 26.3.2, which was the base of `dev` then; "the base" below means that one. Since [E-1105](../fixes/base-45.20261228/README.md) the base of `dev` is Bazzite 45.20261228. Among the packages that the reading of the graphics path covered, the two differ only in Mesa (26.3.3, twelve packages for x86_64 and i686) and `cardwire` (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the versions as they are now.

## Summary of the first reading

Nothing here was measured; every result comes from source code, package records and bug reports. TGOS ships Fedora's KWin 6.8.4-3, which is tag v6.8.4 plus one patch (610e4f3b), and TGOS changes only KWin's look, not its display behavior. KDE plans 6.8.5 for 2027-01-05, eight days after this reading, and it should bring all 33 non-translation commits that were on the branch on 2026-12-28. Carrying patches before then is not worth a KWin package of our own. The three KWin commits that this reading started from (5745d8f3, d9c2c75e and 0737c037, see KWIN-03) do little for one monitor without screen recording. For PCs with two monitors a fourth one, aceb3283, matters more: without it KWin 6.8.4-3 can pace a game by the wrong monitor. The strongest lead for the development PC is KDE bug 530213, which reports micro-stutter that began between KWin 6.8.3 and 6.8.4 on the same graphics card, an RX 9070 XT. It is unconfirmed upstream, and KWin 6.8.3 against 6.8.4 is the test that would settle it. In release builds overlay planes are off for every vendor, and HDR, Night Light or a color profile make KWin compose every full-screen game. At 240 Hz without Adaptive Sync, KWin 6.8.4 always plans two refreshes ahead, which costs about 4 ms of delay but not evenness. Bazzite 45.20261228, the base of `dev` since E-1105, has the same KWin, gamescope, Xwayland and kernel as the base that was read, and of these parts only Mesa is newer (26.3.3); Bazzite's testing adds kernel 7.3.9-ogc2.1.

## Summary of the second reading

Nothing was measured. We opened the cited KWin source, commits, Fedora package files and bug reports ourselves. Nine findings hold (KWIN-02 to 05, 07 to 09, 11, 12) and three hold in part. No finding is refuted, but one piece of evidence is wrong.

- **KWIN-01:** the report is quoted correctly, but KDE bug 529913 describes the same mouse-only judder on KWin 6.8.3 as well, with perfect frame delivery. The proposed 6.8.3 against 6.8.4 test is still worth doing. Frame logs alone can miss the effect, and Fedora's 6.8.3-2 already carries two of the input commits of 6.8.4.
- **KWIN-06:** true at 240 Hz. For 165 to 180 Hz the claim that one refresh is enough is only the best case. On Intel graphics the default margin is even reported as too small (bug 529053, confirmed by KDE).
- **KWIN-10:** the conclusion holds, the reason does not. Scripted effects do not block direct scanout for the whole screen; only the area of the moving window is excluded.

Waiting for KWin 6.8.5 (planned for 2027-01-05) is right, and no proposed action weakens a security invariant. For KWIN-12, nobody has compared the driver in our NVIDIA base yet.

One open point of the first reader is answered for the build: the package gives `kwin_wayland` the capability `cap_sys_nice`, and `image/build/root-programs.py` lists it and reports any difference.

During the second reading, `lab/bases.sh` held a move to Bazzite 45.20261228 that was prepared and not yet committed; the committed file still pinned the older base. That move is E-1105.

Not covered: the second reading made no lists of its own for the newer base's packages and for the commits on master that are not on Plasma/6.8 (822 by ancestry, 417 after the choice that [the README](README.md) describes). It used the first reader's lists (the two package lists were not kept; the commits are in [master-not-in-68.txt](kwin/master-not-in-68.txt)), because its own listing of master failed: the container could start no new process.

## Findings

### KWIN-01: An open KDE report describes micro-stutter that began with KWin 6.8.4 on an RX 9070 XT; compare 6.8.3 with 6.8.4

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: right in part.**
- **What TGOS ships:** kwin 6.8.4-3.fc45 (the package list of the base, read from its package database)
- **Sources:**
  - READ https://bugs.kde.org/show_bug.cgi?id=530213 (UNCONFIRMED, 2026-12-12): RX 9070 XT, 6.8.3-3 smooth, 6.8.4-1 micro-stutter, smooth again after the downgrade, only the KWin package changed. In games it shows when the mouse moves the camera, not with a controller. It stays with the second monitor disabled
  - READ the same bug, comment 1: also an RX 9070 XT (240 Hz + 100 Hz), browser scrolling stutters on 6.8.4 and is smooth with one monitor. That fits KWIN-02, the first report does not
  - READ https://bugs.kde.org/show_bug.cgi?id=530121 and commit ef71b9fe85: wobbly windows judder since 6.8.4. That explains only this effect, which is not enabled by default (src/plugins/wobblywindows metadata) and which TGOS does not enable
  - READ git log v6.8.3..v6.8.4: commits on the path of a full-screen game or its mouse are 5e7b8585ff, 4881e5cdca, 4aa0d6bf00, f09c4c18e2, 5f6de63e2e, 90cf38f7ef, 1ec6bfff64 and 47f0382204
  - INFERRED: none of these commits is shown to be the cause
- **Upstream:** No KWin developer had answered in the bug on 2026-12-28. No repair is linked.
- **Applies to:** RX 9070 XT by the report. It could apply to the development PC: same card, same KWin version, 240 Hz.
- **Expected effect:** Unknown until it is tested. If 6.8.3 is smooth on the development PC, this is a main cause of the stutter that was reported from that PC (reported, not recorded); if not, KWin 6.8.4 as a new regression is ruled out.
- **Proposed step:** Build a test image with kwin 6.8.3 from Fedora's build archive, or replace the package temporarily, and compare it with 6.8.4-3 in the same game, moving the camera once by mouse and once by controller. Do not ship 6.8.3: it lacks the 6.8.4 repairs.
- **Measurement:** Development PC only: one sign-in per version (a restart if the image is swapped). KWIN_LOG_PERFORMANCE_DATA=1 writes one CSV per monitor with target and real pageflip times; add bench/gameperf.py. Three runs of 60 s per version, HDR and Adaptive Sync unchanged.
- **Security:** none; the test package needs the image's normal signature path
- **Correction by the second reader:** The report exists and is quoted correctly, but two things are missing. First, bug 529913 describes the same symptom (mouse yes, controller no) on 6.8.3 as well, so 'smooth on 6.8.3' is not certain and KWin 6.8.4 may not be the start of it. Second, that report found perfect frame delivery during the judder. The mouse-only symptom points at input timing at least as much as at frame timing. Fedora's 6.8.3-2 also already contains two of the input commits from 6.8.4, so a comparison with that build cannot rule those two out; 6.8.3-1 lacks them.
- **The second reader on the step:** The comparison is sound and touches no security invariant, but the measurement as written can miss the effect. KWIN_LOG_PERFORMANCE_DATA and bench/gameperf.py record frames, not mouse events. Add a blind judgment by the player, mouse against controller, a run of at least 30 minutes, and a log of pointer event times. Name the build used: 6.8.3-1 for a clean comparison. By the package requirement a 6.8.3 build should load with Qt 6.12.1 (inferred, not tried). Only the maintainer changes the image or signs out on the development PC.
- **What the second reader opened:**
  - https://bugs.kde.org/show_bug.cgi?id=530213 (REST, comments 0 to 2): the quotes are right. UNCONFIRMED, no developer answer. Comment 2 says games still stutter with only the 165 Hz monitor enabled.
  - https://bugs.kde.org/show_bug.cgi?id=529913 (UNCONFIRMED, 2026-12-06, NVIDIA): judder on mouse look and not with a gamepad, in full-screen games through Xwayland, on KWin 6.8.3 AND 6.8.4, after 20 to 30 minutes. The reporter measured even frame delivery while it juddered.
  - Diffs of 4881e5cdca, 1ec6bfff64, 47f0382204, 19404161bc, 4aa0d6bf00, f09c4c18e2, 5f6de63e2e, 90cf38f7ef and 5e7b8585ff in a clone of KWin's repository. None shows an obvious cause for one monitor.
  - Fedora package commit 8a80222: 6.8.3-2 already carries 19404161bc and 47f0382204.
  - Base package database: kwin 6.8.4-3 requires libQt6Gui.so.6(Qt_6.12_PRIVATE_API), not one exact 6.12.x version.

### KWIN-02: With two monitors, KWin 6.8.4-3 can pace a game by the wrong monitor (aceb3283 is missing)

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4-3 has 5e7b8585ff (new choice of the primary view) and 610e4f3b, but not aceb3283b9
- **Sources:**
  - READ src/scene/surfaceitem_wayland.cpp, SurfaceItemWayland::primaryView() at v6.8.4: the first view found does not store its pixel count, so any second view that holds part of the surface wins
  - READ commit aceb3283b9: "Otherwise the next view always wins, even if it only contains the window shadow."
  - READ handleFramePainted() and handlePrepareFrame(): presentation feedback, the FIFO barrier and commit timing follow only the primary view
  - READ Fedora package source, branch f45, kwin.spec: Patch0 is 610e4f3b and the only patch
  - INFERRED: a game window that reaches onto a slower second monitor can be held to that monitor's rate. A full-screen game is hit only if rounding at a fractional scale puts a pixel on the neighbor; that was not checked
- **Upstream:** On Plasma/6.8 since 2026-12-13 (aceb3283b9, from master 51b20fc946). First version: 6.8.5.
- **Applies to:** PCs of any vendor with two or more monitors. Not the development PC with its one monitor.
- **Expected effect:** Removes wrong pacing of windows that touch two monitors. Certain in the code; how often games hit it is unknown.
- **Proposed step:** Take it with KWin 6.8.5. If 6.8.5 slips by weeks and a KWin package has to be built anyway, this one-line patch goes first.
- **Measurement:** In a VM or container with two virtual outputs of different rates: vkcube --wsi wayland --present_mode 2 in a window that overlaps the second output by some pixels; count presents per second before and after.
- **Security:** none
- **Correction by the second reader:** The fault is as described. With one monitor the function returns that monitor, so the development PC is not affected. Two additions: the wrong monitor wins only when it comes later in KWin's list of views, so it depends on the order of the monitors. And KI-190 (X11 full-screen windows one pixel too large at some scales) is a plausible way for a full-screen Proton game to reach a pixel onto the neighbor; this is inferred and nobody tested it.
- **The second reader on the step:** Sound and safe. The proposed test with two virtual outputs can show the fault. It should run once with each order of the two outputs, and once with a full-screen X11 window at a scale from KI-190.
- **What the second reader opened:**
  - src/scene/surfaceitem_wayland.cpp at v6.8.4, primaryView(): the first view is stored without its pixel count (currentPixels stays 0), so any later view with at least one pixel wins.
  - Full diffs of 5e7b8585ff, aceb3283b9 and 610e4f3b0f; aceb3283 is not an ancestor of v6.8.4.
  - Fedora's package source for kwin, kwin.spec: Patch0 is 610e4f3b and the only patch.
  - handlePrepareFrame() and handleFramePainted() at v6.8.4: feedback, FIFO barrier and commit timing follow the primary view only. Frame callbacks still go out for every view.
  - Bug 530213 comment 1: windows maximized on, or snapped to the edge of, the main screen stutter with a second screen on.

### KWIN-03: Wait for KWin 6.8.5 (planned 2027-01-05) instead of carrying patches

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** kwin 6.8.4-3; Fedora's 6.8.4-4 changes only package relations
- **Sources:**
  - READ https://community.kde.org/Schedules/Plasma_6: 6.8.5 on 2027-01-05, 6.8.6 on 2027-03-16, 6.9.0 on 2027-02-23
  - READ git ls-remote --tags: v6.8.4 is the newest 6.8 tag
  - READ 5745d8f3f6: frame callbacks go only to the primary view; bug 498628 is about mirrored screens. No change with one monitor and no recording
  - READ d9c2c75e6d: no surface is a layer candidate for 1 s after a size change. Written for overlay planes, which are off in release builds (KWIN-05). INFERRED: isCandidate() also decides about full-screen scanout, so a game is composed during its first second after a size change
  - READ 0737c03773: a window with opacity above another is no longer ignored in the search for scanout (bug 529791). This repairs a wrong picture, not frame times
  - READ eb4bc6e440: crash of KWin (SIGFPE) with Adaptive Sync or tearing on when a client destroys a subsurface, bug 530163. READ 72528efdde: another crash, bug 529643
  - READ 75712dbca7: transactions of nested subsurfaces could get stuck, bug 529709
- **Upstream:** All of these are on Plasma/6.8 after v6.8.4 and should be in 6.8.5. The branch had 33 commits without translations after v6.8.4; the first reader's list of them was not kept.
- **Applies to:** All PCs. The crash repairs apply to the development PC when Adaptive Sync or tearing is on.
- **Expected effect:** Two crash causes and one freeze removed. No better frame times expected on one monitor without recording.
- **Proposed step:** Do not build a KWin package of our own now. Take the first Bazzite base with 6.8.5. Reconsider only if none exists by the middle of January 2027.
- **Measurement:** No frame time test needed for the choice. After the new base, repeat the project's normal A/B run (bench/gameperf.py) on the development PC once.
- **Security:** none. A KWin package of our own would add a compositor build to maintain and sign.
- **Correction by the second reader:** No fault in the facts. The inference about d9c2c75e is supported by the code: isCandidate() returns false for one second after a size change, the item is then counted as occupied and the scene is composed. One detail to add: in 6.8.4-3 a screen recording still causes extra frame callbacks, because 610e4f3b repairs only the choice of the primary view. 5745d8f3 closes that, so 6.8.5 matters more for people who record or stream their games.
- **The second reader on the step:** Sound and safe. Waiting the eight days until 2027-01-05 adds no build and no signing work. The crash repaired by eb4bc6e440 needs Adaptive Sync or tearing on, which fits the development PC when either is used.
- **What the second reader opened:**
  - https://community.kde.org/Schedules/Plasma_6: 6.8.5 on 2027-01-05, 6.9.0 on 2027-02-23, 6.8.6 on 2027-03-16.
  - git ls-remote --tags on the kwin remote: v6.8.4 is the newest 6.8 tag; no v6.8.5 and no v6.9 tag.
  - git log v6.8.4..origin/Plasma/6.8 without translations: 33 commits, the same ones that the first reader had listed.
  - Full diffs of 5745d8f3f6, d9c2c75e6d, 2996437a4a, 0737c03773, eb4bc6e440, 72528efdde and 75712dbca7. All say what the finding claims.
  - KDE bugs 498628, 530163, 529709, 529643: fixed in 6.8.5. Bug 529791: fixed in 6.8.5/6.9.0.

### KWIN-04: HDR, Night Light or a color profile make KWin compose every full-screen game

- **Kind:** a default worth a second look. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4 with plane color pipelines off unless KWIN_DRM_USE_COLOR_PIPELINE=1. No KWIN_ variable is set for the desktop session in the base or in TGOS
- **Sources:**
  - READ src/backends/drm/drm_gpu.cpp, initDrmResources(): m_colorPipelineSupported = s_colorPipelineEnv.value_or(false) && ...
  - READ src/backends/drm/drm_egl_layer.cpp, earlyScanoutChecks(): refused with a shadow buffer, or when the layer's color pipeline is not the identity and no plane pipeline matches
  - READ https://bugs.kde.org/show_bug.cgi?id=528186 (RX 9070 XT, RESOLVED WONTFIX): scanout is lost with each of Night Light, built-in color profile, ICC profile and HDR
  - READ https://bugs.kde.org/show_bug.cgi?id=530155: also for a game that outputs HDR10. A KWin developer expects 6.9 to keep color pipelines off by default because amdgpu repairs are pending
  - READ https://bugs.kde.org/show_bug.cgi?id=529515: the developer says color pipelines on also in effect disable tearing until a kernel repair
- **Upstream:** Off on purpose. The follow-up repair of bug 527628 (8c5bd6e6 on 6.8, 283c0c1d88 on master) is already in 6.8.4. Work item 328 in KWin's tracker (night light with post-blend offloading) is open.
- **Applies to:** All vendors. The development PC has HDR on, so its full-screen games are composed (INFERRED from the code and both bugs).
- **Expected effect:** Each frame costs one extra full-screen pass at 4K. Its cost there is unknown until measured. Scanout is not always faster: bug 528669 reports about 700 fps with it and 1220 without in an unlimited game.
- **Proposed step:** Change no default from this reading. Tell players that Night Light and color profiles cost direct scanout just as HDR does, and keep both off in comparisons.
- **Measurement:** Development PC: HDR off against HDR on at the same game spot. KWin's "Show Compositing" effect shows whether scanout is active.
- **Security:** none
- **Correction by the second reader:** Correct. Bug 528669 (700 against 1220 fps) was measured on an Intel processor graphics chip at 1080p with an unlimited game; it says little about a Radeon at 4K. Bug 530155 is in the state NEEDSINFO, so its HDR10 statement is the reporter's, on three vendors, not a finding of KDE.
- **Added on 2026-12-29, after both readings** ([what was read](kernel/ogc2.1-build.txt)): why "off on purpose".
  - READ commit 86a66f6d52 (2026-03-20): the variable was added with color pipelines on by default.
  - READ commit 01222b41cb (2026-10-08, on Plasma/6.8 only, in v6.8.1 and later): "backends/drm: disable color pipelines for 6.8. There's some remaining issues, some of which seem to be on the driver side. Until they're figured out, efficiency is less important than visible color problems in games and videos. CCBUG: 525839"
  - READ https://bugs.kde.org/show_bug.cgi?id=525839 (CONFIRMED, open on 2026-12-29, reported against 6.7.90, eleven duplicates): wrong colors in games with direct scanout and no pointer in sight, right when composed or with a pointer in sight; the reporter's monitor has no HDR. KWin's developer calls it a regression from merge request 9640, which was not opened, and writes that "the LUTs in a lot of hardware have a lot less resolution than I expected"
  - INFERRED: that merge request is commit 9ca199df4d (written 2026-07-21, on the main branch since 2026-08-28, first in v6.7.90, the version the bug was reported against; it offloads a full-screen layer's last conversion to the output), by its content alone: its message says that plane gamma tables are often too coarse. The main branch got 16 commits on that day. Two more of them are about color pipelines and their tables (fe8c18da2c, 25f3db3ef3) and may belong to the same request; three are about color profiles (59ae700f62, eb6a57fba6, b23f4973e3) ([section 5](kernel/ogc2.1-build.txt))
  - READ origin/master at 24f303f3f9 (2026-12-28): `s_colorPipelineEnv.value_or(true)`. No commit there was found that repairs the coarse tables. Against that stands bug 530155 comment 1 (above): a developer expects 6.9 to keep them off
  - READ https://bugs.kde.org/show_bug.cgi?id=527628 (RESOLVED FIXED in 6.8.2 by 8c5bd6e6): with pipelines off (6.8.1, or 6.8.0 with the variable at 0) KWin still offloaded after blending, and games lost much of their frame rate; one reporter there has an RX 9070 XT on a 4K monitor at 240 Hz. Comment 16 (2026-12-19) is one person's report on 6.8.4 with an RX 9070: 40 to 50 % fewer frames while a file manager's window is open, gone with the variable. Nobody has confirmed it
  - INFERRED: setting the variable on a PC trades a drawing pass for the risk of wrong colors that KDE names, and on a Radeon it needs a kernel with the planes' pipeline first (KERNEL-01 in [kernel.md](kernel.md)). It is a measurement, not a default
- **The second reader on the step:** Sound. It changes no default. 'Show Compositing' shows whether scanout is active, but the effect must be off again before the frames are recorded.
- **What the second reader opened:**
  - src/backends/drm/drm_gpu.cpp line 207 at v6.8.4: color pipelines only with KWIN_DRM_USE_COLOR_PIPELINE set to true.
  - src/backends/drm/drm_egl_layer.cpp earlyScanoutChecks(): the conditions are as quoted.
  - src/backends/drm/drm_output.cpp setPostBlendPipeline(): also returns false without color pipelines, so the newer post-blend path in setupLayers() does not help either.
  - KDE bugs 528186 (RX 9070 XT, WONTFIX), 530155, 529515 and 528669: the statements are there.
  - 8c5bd6e6 is an ancestor of v6.8.4.
  - grep over the unpacked base and TGOS: no KWIN_ variable for the desktop session by default.

### KWIN-05: Overlay planes are off for all vendors in release builds

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4: DrmOutput::recommendsOverlayUse() returns false when the patch level is below 80
- **Sources:**
  - READ src/backends/drm/drm_output.cpp, recommendsOverlayUse(): "amdgpu on some hardware has really slow atomic tests when overlays are involved" and "release version: play it really safe for now"
  - READ src/compositor.cpp, composite(): generic layers are filtered out unless KWIN_USE_OVERLAYS is set; the primary and the cursor plane remain
  - READ usr/lib/systemd/user/plasma-login-kwin_wayland.service in the base sets KWIN_USE_OVERLAYS=0, for the sign-in screen only
- **Upstream:** Master enables overlays on NVIDIA with driver 615.78.08 or newer (85cb38fbf5), only in development builds.
- **Applies to:** All PCs, including the development PC
- **Expected effect:** None. A notification or on-screen display above a game means composition while it is visible.
- **Proposed step:** Do not set KWIN_USE_OVERLAYS. The overlay part of d9c2c75e needs no hurry for the same reason.
- **Measurement:** None needed
- **Security:** none
- **The second reader on the step:** Sound: no action. Setting KWIN_USE_OVERLAYS=1 on amdgpu would invite the slow atomic tests that the source names.
- **What the second reader opened:**
  - src/backends/drm/drm_output.cpp lines 368 to 380 at v6.8.4: false for every release version.
  - src/compositor.cpp composite() at v6.8.4: generic layers are filtered out unless KWIN_USE_OVERLAYS is set.
  - usr/lib/systemd/user/plasma-login-kwin_wayland.service in the base: KWIN_USE_OVERLAYS=0; plasma-kwin_wayland.service sets nothing.
  - Commit 78cf240782: overlays were switched off on Intel again in 6.8.4.

### KWIN-06: At 240 Hz without Adaptive Sync, KWin 6.8.4 always plans two refreshes ahead

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** KWin 6.8.4 render loop with a fixed 1 ms on top of its estimate; KWIN_DRM_OVERRIDE_SAFETY_MARGIN defaults to 1000 us
- **Sources:**
  - READ src/core/renderloop.cpp, scheduleRepaint(): lead = min(render estimate + safety margin + 1 ms, 2 refreshes). notifyFrameCompleted(): the estimate is at least 2 ms
  - READ src/backends/drm/drm_commit_thread.cpp, setModeInfo(): safety margin = vblank time + 1 ms
  - INFERRED by arithmetic: the lead is at least 4 ms plus the vblank time, for example 4.2 ms, and a refresh at 240 Hz is 4.17 ms. So triple buffering never ends. From 60 to 180 Hz the lead fits into one refresh
  - READ the same function: with Adaptive Sync or tearing only one frame is pending and drawing starts at once
- **Upstream:** Master 7ad0ec689a (written 2026-06-15, on the main branch since 2026-10-20) measures from the planned wake-up and drops the fixed 1 ms. Not on Plasma/6.8, so first in 6.9.0 (2027-02-23). Merge request 10573 (triple buffering for recurring spikes) is open.
- **Applies to:** Monitors of about 240 Hz and more with Adaptive Sync off, any vendor. Applies to the development PC in that mode.
- **Expected effect:** Up to one refresh (about 4 ms) more delay. It does not explain stutter; the longer lead guards against missed refreshes.
- **Proposed step:** Change nothing now. Do not lower the safety margin without a measurement: it could cause missed refreshes. Check again with Plasma 6.9.
- **Measurement:** Development PC: KWIN_LOG_PERFORMANCE_DATA=1, Adaptive Sync off, 60 s of a game; compare target and real pageflip times for missed refreshes and the lead. Needs a new sign-in.
- **Security:** none
- **Correction by the second reader:** The result for 240 Hz holds: the lead is at least 4 ms plus the vblank time, and a refresh is 4.17 ms. The sentence 'from 60 to 180 Hz the lead fits into one refresh' is only the best case. The safety margin can grow by up to half a refresh, twice the variance is added to the render estimate, and the way back to one refresh needs a lead under 95 % of a refresh. At 165 to 180 Hz a render estimate a little above 2 ms is enough to stay at two. The finding also misses the opposite fault: on Intel graphics the default margin is reported as too small and causes late frames.
- **The second reader on the step:** Sound: change nothing now, and never lower the margin without a measurement. The measurement can show late frames. Add one run with KWIN_DRM_OVERRIDE_SAFETY_MARGIN=2500 on an Intel PC, since that is the direction with a confirmed bug.
- **What the second reader opened:**
  - src/core/renderloop.cpp scheduleRepaint() and notifyFrameCompleted(), src/core/renderjournal.cpp, src/backends/drm/drm_commit_thread.cpp setModeInfo() and submit() at v6.8.4.
  - src/backends/drm/drm_connector.cpp vblankTime().
  - Commit 7ad0ec689a on master: drops the fixed 1 ms and measures from the planned wake-up. Not on Plasma/6.8.
  - https://bugs.kde.org/show_bug.cgi?id=529053 (CONFIRMED): on an Intel i915 laptop at 165 Hz the default margin made 5.2 % of frames late; 2500 us made it 0.02 %.

### KWIN-07: Check that KWin draws on the graphics card and not on the processor graphics

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4 picks one GPU for all monitors at its first start and keeps it; TGOS and the base set no KWIN_DRM_DEVICES
- **Sources:**
  - READ src/compositor.cpp, selectRenderDevice(): most internal, then most desktop monitors wins; with a tie the first device stays
  - READ attemptOpenGLCompositing(): m_primaryDevice is set once and reused
  - READ master 4bd3a4a32e: "With the old code, you had to reboot to get full performance if you had all screens connected to the iGPU"
  - READ master 4a1d8ca6d4: composing each output on its own GPU "can greatly improve performance on some multi-gpu setups"
  - INFERRED: if no monitor is seen when KWin starts (switched off, asleep), a PC with both GPUs may choose the wrong one, and composed frames are then copied between GPUs until the next sign-in
- **Upstream:** Changed on master (4bd3a4a32e, 4a1d8ca6d4, 25b5f3c0da), not on Plasma/6.8. First in 6.9.0.
- **Applies to:** PCs with two GPUs. The development PC has its processor graphics enabled. In the normal case, with the monitor on at sign-in, the Radeon wins.
- **Expected effect:** None when the choice is right. When it is wrong, composed frames (always the case with HDR on) cost a copy between GPUs. How often that happens is unknown.
- **Proposed step:** Look first. If the wrong GPU is ever seen, consider a small check that names it to the player. Do not set a fixed KWIN_DRM_DEVICES in the image: device numbers differ between PCs.
- **Measurement:** Development PC, no restart: read the renderer name in qdbus org.kde.KWin /KWin supportInformation. Repeat once after signing in with the monitor off.
- **Security:** none
- **Correction by the second reader:** Correct in the code. Two limits: the case with no monitor at KWin's start is an inference, and nothing shows that it happens on the development PC. prepareDirectScanout() also refuses buffers from another GPU, so a wrong choice affects composed frames and the copy, as stated.
- **The second reader on the step:** Sound, cheap and read-only. The second half (sign in with the monitor off) is the maintainer's to do, and optional. Not fixing KWIN_DRM_DEVICES in the image is right.
- **What the second reader opened:**
  - src/compositor.cpp selectRenderDevice() at v6.8.4: std::ranges::min_element, so the first device stays on a tie.
  - attemptOpenGLCompositing(): m_primaryDevice is reused once it is set. The constructor chooses again only when the primary GPU is removed.
  - Commits 4bd3a4a32e and 4a1d8ca6d4: the quotes are there; both are only on master.

### KWIN-08: Adaptive Sync is "Never" for every new monitor, and tearing needs a request from the game

- **Kind:** a default worth a second look. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin's own defaults; neither Bazzite nor TGOS changes them
- **Sources:**
  - READ src/outputconfigurationstore.cpp line 752: vrrPolicy falls back to VrrPolicy::Never
  - READ src/compositor.cpp, composite(): Automatic uses VRR only for an active window that wantsAdaptiveSync(), which is true in full screen (src/window.cpp:4161)
  - READ src/kwin.kcfg: AllowTearing default true. composite(): tearing also needs an active full-screen window and a request by the game or a window rule
  - READ src/compositor.cpp and renderloop.cpp: while a game drives the refresh, other repaints wait 33 ms, and cursor moves wait at most 1/30 s
  - READ usr/share/kde-settings/kde-profile/default/xdg/kwinrc in the base sets only the virtual keyboard; packaging/look/install.sh in TGOS sets nothing for VRR or tearing
  - READ https://bugs.kde.org/show_bug.cgi?id=529515: "Atomic commit failed: EBUSY" and stutter on an RX 7900 XTX, gone with tearing off
- **Upstream:** Nothing newer found for the defaults.
- **Applies to:** All PCs with a VRR monitor. For the development PC the maintainer reports that both settings were tried (reported, not recorded); if so, this does not explain the stutter there.
- **Expected effect:** "Automatic" can make frame rates below the monitor's rate look more even. It can also cause brightness flicker on some monitors, so the default is a trade-off.
- **Proposed step:** Keep both defaults. Point players to Adaptive Sync: Automatic, and add to the stutter advice: try with "Allow tearing in fullscreen" off, and look for EBUSY lines in KWin's log.
- **Measurement:** PC with a graphics card: tearing on against off in one game, count "Atomic commit failed" lines and use bench/gameperf.py. No restart.
- **Security:** none
- **Correction by the second reader:** Correct. Bug 529515 is one reporter with two monitors on KWin 6.8.3 and is in the state NEEDSINFO; it is a hint, not an established cause. docs/linux-annoyances.md already explains that Adaptive Sync is off on new monitors, so only the advice about tearing and EBUSY would be new.
- **The second reader on the step:** Sound. Keeping tearing on follows D-208. The advice must say that it rests on one report. The count of 'Atomic commit failed' lines should separate EBUSY from EINVAL (KI-247).
- **What the second reader opened:**
  - src/outputconfigurationstore.cpp at v6.8.4: vrrPolicy falls back to VrrPolicy::Never.
  - src/window.cpp wantsAdaptiveSync() and wantsTearing(); src/kwin.kcfg AllowTearing default true; src/compositor.cpp composite().
  - src/core/renderloop.cpp scheduleRepaint() and repaintDriver(): the 33 ms delay for other repaints.
  - usr/share/kde-settings/kde-profile/default/xdg/kwinrc in the base and packaging/look/install.sh lines 179 to 189: nothing for Adaptive Sync or tearing.
  - https://bugs.kde.org/show_bug.cgi?id=529515: EBUSY and stutter gone with tearing off, tested for 15 minutes by the reporter.

### KWIN-09: A newer base brings Mesa 26.3.3 but no newer KWin

- **Kind:** already right. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** The base that was read, 45.20261221, ships KWin 6.8.4-3, Mesa 26.3.2, kernel 7.3.9-ogc1.1 and terra-gamescope 3.17.2^1-1. The base of `dev` since E-1105, 45.20261228, ships Mesa 26.3.3 and the same versions of the other three; [packages.tsv](../fixes/base-45.20261228/packages.tsv) of E-1105 lists the 21 package names that differ
- **Sources:**
  - READ output of tools/base-news.py: stable is 45.20261228 with kernel 7.3.9-ogc1.1; testing-45.20261228 has 7.3.9-ogc2.1 (reported, not recorded: the output was not kept; [a run of 2026-12-29](kernel/base-news-2026-12-29.txt) is)
  - READ the package database layer of both images from the registry, compared with the package list of the base (read from its package database): in stable Mesa is 26.3.3-1; KWin, gamescope and Xwayland are the same versions
  - READ the same for testing: Mesa 26.3.3-1, kernel 7.3.9-ogc2.1, KWin unchanged
- **Upstream:** Bazzite stable 45.20261228 was made on 2026-12-28.
- **Applies to:** All PCs
- **Expected effect:** Nothing from KWin. What Mesa 26.3.3 changes was not read here; see [mesa.md](mesa.md) and E-1105.
- **Proposed step:** Decide about 45.20261228 by what Mesa 26.3.3 repairs. For KWin, wait for the base with 6.8.5. (Decided since: `dev` moves to 45.20261228 with E-1105, [D-570](../../docs/decisions.md#d-570).)
- **Measurement:** The project's normal A/B run after a base change
- **Security:** none; the build checks the base's signature as usual
- **Correction by the second reader:** The versions are right. During the second reading a move to 45.20261228 was already prepared, and not yet committed, in `lab/bases.sh` and three files under `data/reference`, so the decision seemed to be in progress. For that reason `tools/base-news.py` printed 45.20261228 as TGOS's own base in that run.
- **The second reader on the step:** Sound. The base's signature is checked in the build as before.
- **What the second reader opened:**
  - Own run of tools/base-news.py: stable is 45.20261228 with kernel 7.3.9-ogc1.1, testing-45.20261228 has 7.3.9-ogc2.1 (reported, not recorded: the output was not kept).
  - Own comparison of the first reader's package lists of the stable and the testing image of 45.20261228 (the lists were not kept) with the package list of the base (read from its package database): Mesa 26.3.3-1; KWin 6.8.4-3, terra-gamescope 3.17.2^1-1 and Xwayland 26.0.99.903-1 are unchanged. We used the first reader's lists and did not download the package databases again.
  - `lab/bases.sh`: the committed file pinned the older base's digest; a change to Bazzite 45.20261228 was prepared and not yet committed.

### KWIN-10: TGOS's look does not block direct scanout of a running game

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** packaging/look: KWin effects fullscreen, maximize, squash, scale and fadingpopups, the frame org.tgos.frame, four groups of kwinrc settings
- **Sources:**
  - READ src/effect/effect.cpp:535: blocksDirectScanout() is true by default, and animationeffect does not change it, so a scripted effect blocks scanout while it moves
  - READ packaging/look/files/usr/share/kwin/effects/*/contents/code/main.js: motions of 100 to 200 ms, one hold of 500 ms in maximize, and no lasting set()
  - READ src/window.cpp:2729: a window without a frame has no rounded corners, so a full-screen game is not clipped
  - READ packaging/look/install.sh lines 179 to 189: buttons, frame, HighlightWindows=false, shakecursorEnabled=false, SlideOutTime=100
- **Upstream:** nothing newer found
- **Applies to:** All PCs, including the development PC
- **Expected effect:** None during play. Scanout pauses for a moment while a window or menu moves.
- **Proposed step:** No change. A future effect of the look must not stay active (no lasting set()) while a game runs.
- **Measurement:** In a VM: "Show Compositing" with a full-screen test window, before and after opening a menu
- **Security:** none
- **Correction by the second reader:** The conclusion holds, but the evidence given is wrong. The finding says that animationeffect does not change the default and that a scripted effect therefore blocks scanout while it moves. In fact scripted effects inherit 'false' from CrossFadeEffect and never block scanout for the whole screen. What is excluded is the area of the animated window, so a game is composed only while the moving window lies over it, or is itself the one that moves.
- **The second reader on the step:** Sound: no change. The advice against a lasting set() stays right, for the reason that an item with effects is no scanout candidate. The proposed VM test cannot show direct scanout reliably, because it depends on the virtual graphics driver; a PC is better.
- **What the second reader opened:**
  - src/effect/animationeffect.h line 194 at v6.8.4: AnimationEffect derives from CrossFadeEffect. src/effect/offscreeneffect.cpp lines 476 to 479: CrossFadeEffect::blocksDirectScanout() returns false. src/scripting/scriptedeffect.h line 26: ScriptedEffect derives from AnimationEffect and does not override it.
  - src/scene/workspacescene.cpp findOverlayCandidates(): an item with effects marks its own area as 'effected'.
  - src/window.cpp updateDecorationBorderRadius(): no radius without a decoration.
  - packaging/look/files/usr/share/kwin/effects/*/contents/code/main.js: motions of 100 to 200 ms, one hold of 500 ms, no lasting set().
  - The notes of the first reading of TGOS's desktop (not kept): that reading came to the same result on its own. It is DESK-07 in [desktop.md](desktop.md).

### KWIN-11: Scale 1.75 at 4K gives Xwayland games the right size

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4 with XwaylandClientsScale at its default (true): X11 games draw at the monitor's full size
- **Sources:**
  - READ src/workspace.cpp:671: readEntry("XwaylandClientsScale", true)
  - READ docs/upstream/kwin-x11-desktop-size.md: the rounding is right at 125, 150, 175 and 200 % at 3840x2160 and wrong at 22 of 40 scales, for example 220 %
  - READ https://bugs.kde.org/show_bug.cgi?id=530267: still CONFIRMED, no linked commit
- **Upstream:** Not repaired on Plasma/6.8 or master as far as the bug says
- **Applies to:** The development PC is not affected at scale 1.75. Other scales and monitors are (KI-190).
- **Expected effect:** None on the development PC
- **Proposed step:** No change; KI-190 already has the workaround and a prepared repair.
- **Measurement:** None needed
- **Security:** none
- **The second reader on the step:** Sound: no action. KI-190 covers the other scales.
- **What the second reader opened:**
  - src/workspace.cpp updateXwaylandScale() at v6.8.4: XwaylandClientsScale defaults to true.
  - docs/upstream/kwin-x11-desktop-size.md: 125, 150, 175 and 200 % are right at 3840x2160, 22 of 40 scales are wrong.
  - https://bugs.kde.org/show_bug.cgi?id=530267: CONFIRMED, no commit linked.

### KWIN-12: NVIDIA: a full-screen game can stay composed because of a missing flag

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4-3 without 5a00377698
- **Sources:**
  - READ commit 5a00377698: KWin sends only the scanout flag, so a client can keep a compressed layout that the plane does not support, and KWin has to compose the full-screen window (seen with NVIDIA 621.73.03 beta)
  - READ commit bdc9f5b22e (bug 528906): a modeset with only the cursor on the primary plane is rejected and the screen stays dark
- **Upstream:** Both on Plasma/6.8 since mid-December 2026; first version 6.8.5
- **Applies to:** NVIDIA PCs, the first one with newer drivers. Not the development PC.
- **Expected effect:** Direct scanout works again for affected games. Which driver our NVIDIA base ships was not compared.
- **Proposed step:** Take it with 6.8.5.
- **Measurement:** PC with an NVIDIA card: "Show Compositing" with a full-screen native Wayland game before and after
- **Security:** none
- **Correction by the second reader:** The two commits say what is claimed. Two limits are missing. The first affects only programs that bind version 6 of linux-dmabuf, and it was seen with one beta driver (621.73.03). Whether the driver in our NVIDIA base is affected was not compared by either reader, so 'can' is the right word and no TGOS PC is known to be hit. The second commit names NVIDIA 'and other drivers' and is about a dark screen after a mode change, not about frame times.
- **The second reader on the step:** Sound: take both with 6.8.5. Compare the driver version in the bazzite-nvidia-open package list before telling anybody that TGOS is affected.
- **What the second reader opened:**
  - Full diffs of 5a00377698 and bdc9f5b22e in a clone of KWin's repository. Both came after v6.8.4 on Plasma/6.8.
  - src/wayland/linuxdmabufv1clientbuffer.cpp at v6.8.4: version 6 of linux-dmabuf is offered, and the sampling flag exists only from that version on.

## What the second reader found in addition

### A second bug report has the mouse-only judder on KWin 6.8.3 too, with perfect frame delivery

- **Sources:**
  - READ https://bugs.kde.org/show_bug.cgi?id=529913 (UNCONFIRMED, 2026-12-06): full-screen games through Xwayland judder on mouse look after 20 to 30 minutes on Plasma 6.8.3 and 6.8.4; a gamepad is smooth; it lasts until the game restarts; X11 on the same PC is smooth
  - READ the same report: 901 presents per 15 s in both sessions, no frame over 33 ms, and even pointer event delivery, measured while it juddered. The PC has an NVIDIA card
  - INFERRED: a frame time log alone can call such a session smooth
- **Why it matters:** The symptom matches the RX 9070 XT report 530213, but it is not tied to 6.8.4 or to AMD. If the stutter reported from the development PC also shows only with the mouse, frame time tools will not find it.
- **Proposed step:** Ask first whether the stutter on the development PC also shows with a controller, and whether it needs 20 to 30 minutes of play and ends with a restart of the game. A frame recorder (`bench/screenpace.py`, not in `dev` yet) on the development PC should also capture the times of pointer events, next to the page flips.

### A ninth commit between 6.8.3 and 6.8.4, and a report of stutter that grows over a session

Added on 2026-12-29 from the second reader's notes; neither point was in this file.

- **Sources:**
  - READ commit b56152aa6c (2026-10-30, in v6.8.4, cherry-picked from beafe35221): "compositor: rework GPU reset handling". KWIN-01 lists eight commits between the two versions that touch the path of a frame; this one changes how KWin learns of a reset of the graphics card and belongs on that list
  - READ https://bugs.kde.org/show_bug.cgi?id=528903 (RESOLVED UPSTREAM, reported 2026-11-16 against 6.8.0, seen up to 6.8.3 with Mesa 26.2.7 and kernels 7.2.11 to 7.3.4, two monitors on amdgpu): stutter of the pointer and the whole desktop that builds up over hours and is gone after signing out and in. The reporter sees it when the pointer moves between the two monitors or when window previews of the task bar open; a game's use of the graphics card drops while it lasts. The reporter's profile shows KWin creating and destroying swapchain buffers. KWin's developer (comment 11): nothing unusual in the profile, and "a good chance you're just seeing the fallout of buffer leaks in Mesa making buffer mapping much more expensive", with a link to Mesa's work item 16615
  - NOT SHOWN: what that Mesa item says and whether it is closed. Its tracker was not opened, and no commit message in Mesa's history names an issue or work item 16615 (two commits of 2022 name merge request 16615, which is something else). In the paths that KWin uses, the 26.3 series has one repair of leaked buffers of radeonsi, 28808183ddf ("radeonsi: free owned BO references when texture import fails", first in 26.3.2)
- **Why it matters:** It is a second, independent way in which a session can become uneven only after some time, like KDE bug 529913 under KWIN-01, and its sign is cheap to look for: does a new sign-in make the game smooth again, without a restart of the PC? The report has two monitors and names no full-screen game as the trigger, and KWin's developer answers about buffers for the pointer; the development PC has one monitor. So this is a question to ask, not a lead.
- **Proposed step:** Add that question to the search on the development PC. If the answer is yes, record `kwin_wayland`'s processor time and the number of its buffer mappings over a session before anything else.

### KWin's default safety margin is reported as too small on Intel graphics

- **Sources:**
  - READ https://bugs.kde.org/show_bug.cgi?id=529053 (CONFIRMED, KWin 6.8.3, Fedora 45, i915, 165 Hz): 5.2 % of frames one refresh late with the default 1 ms, 0.02 % with KWIN_DRM_OVERRIDE_SAFETY_MARGIN=2500
  - READ comment 1 by a KWin developer: a larger margin costs delay for everyone; new kernel support is needed
  - READ src/backends/drm/drm_commit_thread.cpp line 367 at v6.8.4: the default is 1000 us
- **Why it matters:** TGOS also serves PCs with Intel graphics. There, late frames are direct unevenness, and KWin 6.8.4 has the same default.
- **Proposed step:** Do not change the default. Measure on a PC with Intel graphics: KWIN_LOG_PERFORMANCE_DATA=1, five minutes with 1000 and with 2500 us, count page flips that are one refresh late. Each value needs a new sign-in. If it is confirmed, consider an opt-in setting.

### With Adaptive Sync and tearing off, a hidden window behind the game still makes KWin draw

- **Sources:**
  - READ src/scene/item.cpp line 444 at v6.8.4, scheduleRepaintInternal(): no check whether the item is covered by another window
  - READ src/core/renderloop.cpp scheduleRepaint(): other repaints wait 33 ms only with Adaptive Sync or tearing
  - READ https://bugs.kde.org/show_bug.cgi?id=530021 (Intel Arc, 260 Hz, HDR): stutter every 5 to 7 s that the reporter ties to a launcher and a browser behind the game. Closed because its text was written by an AI tool, not because it was judged wrong
  - The reading of TGOS's desktop has the same code reading: DESK-03 in [desktop.md](desktop.md)
- **Why it matters:** A launcher or browser behind a game can take one of the frame slots of a plain 240 Hz session. The effect on evenness is plausible and not shown.
- **Proposed step:** On the development PC, Adaptive Sync off and no tearing: the same game spot with all other windows closed, then with the launcher and a browser open behind the game. Compare late page flips in KWin's log. No restart is needed beyond the sign-in for the log.

### Tearing with a visible cursor means composition, and the mode changes when the cursor comes and goes

- **Sources:**
  - READ src/backends/drm/drm_output.cpp line 112 at v6.8.4, shouldDisableNonPrimaryPlanes(): the cursor plane is off while tearing is wanted, because the kernel rejects such commits
  - READ testPresentation() in the same file: while another plane is still on, the frame goes out without tearing
  - READ https://bugs.kde.org/show_bug.cgi?id=522374 (CONFIRMED): also on AMD cards (RX 7900 XT, Radeon 8060S), one person reports frame drops in a game
  - The first reading noted it (with tearing all planes but the primary one are off, so the game is composed with a drawn cursor), but none of its findings says so
- **Why it matters:** Games that show a pointer in menus or during play switch between two ways of presenting. It applies to all vendors and to the development PC when a game asks for tearing. With HDR on the game is composed anyway, so only the change of mode remains there.
- **Proposed step:** Add it to the stutter advice next to the EBUSY hint: try 'Allow tearing in fullscreen' off. Measure with tearing on and off in a game that shows its cursor, on a PC with a graphics card.

### The opt-in tweak 'software-cursor' costs direct scanout, and TGOS names only the battery

- **Sources:**
  - READ src/scene/workspacescene.cpp layerCandidates() at v6.8.4: with KWIN_FORCE_SW_CURSOR the visible cursor sets needsCompositedScene, so the scene is composed
  - READ image/files/usr/libexec/tgos/tgos-tweak: the tweak sets KWIN_FORCE_SW_CURSOR=1 and gives the battery of a laptop or handheld as its cost
  - READ docs/linux-annoyances.md item 11: the same cost, nothing about games
- **Why it matters:** A player who turned the tweak on loses direct scanout in every game that shows its cursor, on any vendor, and TGOS does not say so.
- **Proposed step:** Correct the text of the tweak and of item 11. Before any stutter comparison, check that the variable is not set: systemctl --user show-environment. The effect can be seen with 'Show Compositing' on a PC.

### Plasma 6.9 will give new monitors a color profile by default, which costs direct scanout

- **Sources:**
  - READ commit 8de14844cf on master (2026-10-26): 'default to the built-in color profile' for monitors that have one, when rendering is done by hardware. Not in v6.8.4
  - READ src/outputconfigurationstore.cpp at v6.8.4: the default is sRGB
  - READ https://bugs.kde.org/show_bug.cgi?id=528186: the built-in color profile alone ends direct scanout on an RX 9070 XT
  - READ https://bugs.kde.org/show_bug.cgi?id=530155 comment 1: a KWin developer expects color pipelines to stay off by default in 6.9
  - INFERRED: with 6.9.0 (planned 2027-02-23) full-screen games on newly seen monitors are composed also without HDR
- **Why it matters:** It would change how games are shown on new TGOS installations of all vendors, without any change by TGOS. Monitors with saved settings keep them.
- **Proposed step:** Put it on the list of checks for the first base with Plasma 6.9: compare sRGB with the built-in profile at the same game spot, and decide about TGOS's default only after that.

## Not covered by the first reading

- No measurement of any kind: the container has no graphics card or monitor.
- Which 6.8.4 commit, if any, causes the stutter in KDE bug 530213. The candidates are listed, none was tested.
- The vblank time of the development PC's 240 Hz mode. The two-refresh result uses assumed values (0.2 and 0.46 ms); a mode with less than 0.17 ms would change it.
- Whether kwin_wayland keeps its cap_sys_nice capability in the image. Fedora's spec sets it, but the unpacked tree has no extended attributes, so this could not be read.
- Bazzite's release notes were not read: GitHub's API refused the request. The versions come from the package databases in the registry instead. The NVIDIA image's packages were not compared.
- The 417 commits of `master-not-in-68.txt` ([the README](README.md) says how they were chosen from the 822 that are on master and not on Plasma/6.8) were sorted by title. Only those on frame timing, scanout, VRR, tearing, color and GPU choice were opened, and not all of them in full.
- How Xwayland passes a game's tearing request to KWin (not read here; [xwayland.md](xwayland.md) is the reading of Xwayland), and the monitor settings saved on the development PC.
- KDE bug 527628 and the measurement of the color pipeline with HDR on were not judged here.
