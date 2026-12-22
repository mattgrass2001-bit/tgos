# Three bugs of other projects, reproduced and fixed without hardware (E-330 to E-332, 2026-12-21 and 22)

What the bugs are and what to do with the fixes: [docs/upstream/](../../docs/upstream/README.md). The changes are in
[docs/upstream/patches/bugs-2026-12-21/](../../docs/upstream/patches/bugs-2026-12-21/). Everything ran in a cloud container
(4 CPUs, no graphics card, no KVM). Nothing ran on the development PC or on TGOS. Nothing was sent to anybody.

An independent reviewer, who had not written the changes, tried to break them: [review-REPORT.md](review-REPORT.md).
[What was done about it](#review) is at the end.

## Mesa

**Level: UNIT**, a test of the driver without a card. Change:
[mesa-amdgpu-cs-retry.diff](../../docs/upstream/patches/bugs-2026-12-21/mesa-amdgpu-cs-retry.diff) against main at
`8b05313634e`.

- [cs-enomem.c](mesa/cs-enomem.c) draws 20 frames with OpenGL ES, with or without a robust context.
- [fail.c](mesa/fail.c) sits between Mesa and Mesa's own `libamdgpu_noop_drm_shim.so`, which stands in for the kernel
  driver of an RX 9070 XT (`AMDGPU_GPU_ID=gfx1201`). From the fifth submission on it makes `FAIL_COUNT` of them fail with
  `-ENOMEM`, each after `FAIL_SLEEP_MS`.
- [run.sh](mesa/run.sh) `LIBDIR FAIL_COUNT [ROBUST]` runs one case, [matrix.sh](mesa/matrix.sh) `LIBDIR` all six. `SHIM_DIR`
  names the directory with the shim.

| Mesa | Log |
|---|---|
| 25.2.8-0ubuntu0.24.04.5 (Ubuntu 24.04) | [ubuntu-25.2.8.log](mesa/ubuntu-25.2.8.log): goes on after 1 and 50 failures, waits without end when they do not stop (killed after 5 s) |
| 26.3.2-2.fc45 (Fedora 45) | [fedora45-26.3.2.log](mesa/fedora45-26.3.2.log): SIGABRT after one failure |
| main | [main-unpatched.log](mesa/main-unpatched.log): SIGABRT after one failure; a robust context is reported lost (0x8255) |
| main with the change | [main-patched.log](mesa/main-patched.log): goes on after 1 and 50 failures; SIGABRT, or a lost robust context, one second after the first of an endless series; goes on after one failure that itself took 1.1 s |

## KWin

**Level: UNIT**, KWin on its virtual output, with software rendering, in a Fedora 45 tree.
Fedora's kwin 6.8.4-3.fc45, Xwayland 24.1.15, KWindowSystem 6.33.0. Change:
[kwin-x11-desktop-size.diff](../../docs/upstream/patches/bugs-2026-12-21/kwin-x11-desktop-size.diff), made on `master` at
`4b22a06`, applied to the tag `v6.8.4` and built there.

- [in45.sh](kwin/in45.sh) runs a command in the Fedora tree (`f45/` beside it, `/work` inside).
- [run.sh](kwin/run.sh) `WIDTH HEIGHT SCALE COMMAND` starts KWin and runs a command in the session; [patched.sh](kwin/patched.sh)
  does it with the KWin that was built.
- [check.sh](kwin/check.sh) `SCALE...` sets each scale with `kscreen-doctor` and starts [fs.c](kwin/fs.c), which prints what
  X11 programs are told and the size of its window: normal, fullscreen, fullscreen with `_NET_WM_FULLSCREEN_MONITORS` set
  as Wine sets it, and back.
- [ktest.sh](kwin/ktest.sh) `TEST [FUNCTION]` runs one of KWin's own tests.
- [rounding.py](kwin/rounding.py) lists the scales at which a mode is rounded wrongly. It only calculates.

| What | Without the change | With it |
|---|---|---|
| 3840x2160 at six scales | [log](kwin/fedora-6.8.4-unpatched.log): desktop wrong at all six, window wrong at 220, 185, 180, 155 % | [log](kwin/6.8.4-patched.log): all right |
| 2560x1440 at 150 % | [log](kwin/fedora-6.8.4-unpatched-1440p.log): window 2561x1440 | [log](kwin/6.8.4-patched-1440p.log): right |
| `testX11Window` | [log](kwin/testX11Window-unpatched.log): 188 passed, 12 failed (10 of them the new test) | [log](kwin/testX11Window-patched.log): 198 passed, 2 failed |
| `testOutputChanges` | [log](kwin/testOutputChanges-unpatched.log): 93 passed, 5 failed | [log](kwin/testOutputChanges-patched.log): the same |

The new test also fails when only the fullscreen part of the change is missing
([log](kwin/testX11Window-without-fullscreen-part.log)), and its two-monitor case fails on the first version of the change
([log](kwin/testX11Window-first-version.log)). The failures that both columns share wait for a frame. `testXwaylandServerRestart`
fails with and without the change too, so it shows nothing here; the reviewer killed Xwayland by hand instead, and the
sizes were right after its restart.

In the unpatched columns "without the change" means Fedora's package for the first two rows, and for the tests the same
build with the two changed `.cpp` files put back.

## HIDP

**Level: VIRTUAL.** QEMU 8.2.2 without KVM. Mainline `acd2544ff` (after 7.4), a minimal kernel
([config-fragment](hidp/config-fragment) on top of `tinyconfig`, plus `CRYPTO_USER_API_SKCIPHER`, `CRYPTO_USER_API_HASH`,
`CRYPTO_ECB`, `CRYPTO_AES` and `CRYPTO_CMAC`, which `btvirt` needs), built with and without the patch. Patch:
[0001-Bluetooth-HIDP-…](../../docs/upstream/patches/bugs-2026-12-21/0001-Bluetooth-HIDP-Zero-pad-short-reports-with-hid_safe_.patch).

- [init](hidp/init) starts BlueZ's `btvirt -l2` (Ubuntu's bluez-test-tools 5.72), two linked virtual controllers, and then
  [hidp.c](hidp/hidp.c): it connects the two over L2CAP, hands the connection to the kernel (`HIDPCONNADD`) and sends 20
  reports each of the full length, one byte less and two bytes less.
- [boot.sh](hidp/boot.sh) `BZIMAGE INITRD` starts it.

Results: [unpatched.log](hidp/unpatched.log) 60, 0 and 0 input events, with "Event data for report 1 was too short";
[patched.log](hidp/patched.log) 60, 60 and 60. (The Bluetooth addresses in the logs are `btvirt`'s own.)

## Review

| Finding | Done |
|---|---|
| K1: one pixel off with two monitors of different scale, where KWin was right before | Changed: each monitor is rounded on its own. New two-monitor case in the test; it fails on the first version |
| K2: `master` was never built | Said in the documents. Still not built |
| K3, K4 (nits): more property updates; the guard window starts with the rounded size | Left, and the first is named in the document |
| M1: the second starts before the first submission | Changed: it starts at the first refusal; new case in the log |
| M2: broken links | Fixed (this file did not exist yet) |
| Mesa nits: one second for each context; the old comment in the loop | Named in the document. The comment is for a person to write |
| H1: `uhid` is BlueZ's default only since 5.73 | The commit message says so; checked in `input.conf` and `device.c` of 5.72 and 5.73 |
| H2: the quoted log line is the virtual gamepad's | The commit message says so; the comment in `hidp.c` is corrected |
| H4 (nit): short answers to `GET_REPORT` are still refused on every path | Outside this patch, not looked into |

The reviewer looked at the first version of the KWin and Mesa changes. The changed parts were tested again as above, but
nobody else has reviewed them.
