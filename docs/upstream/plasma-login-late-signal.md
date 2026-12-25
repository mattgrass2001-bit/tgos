# plasma-login-manager: a desktop that ends with signal 63, and a sign-in screen that stays black (KI-638)

**Status: a finding and what to change. Nothing has been filed.** KDE's rules for AI tools are in [the overview](README.md#what-each-project-says-about-ai). This page is a record for TGOS, **not text for KDE**.

## The fault, in short

Read in `plasma-login-manager` 6.8.4, seen in VMs with that version ([record](../../evidence/the-look/ways-in.md#a-desktop-that-ends-at-once-ki-638)).

1. `jumpToVt()` (`src/common/VirtualTerminal.cpp`) runs in the child that becomes the session (`UserSession::childModifier()`). With `vt_auto` false it calls `handleVtSwitches()`: `VT_SETMODE` with `VT_PROCESS`, `relsig` SIGRTMAX and `acqsig` SIGRTMAX-1, and a handler for
   both. Then it calls `VT_ACTIVATE` and `VT_WAITACTIVE`, and returns, and the child runs the session's program. `exec` sets both handlers back to the default, which ends the process, and the console still has the child as the process to tell.
   `VT_WAITACTIVE` can return as soon as the new console is in front, and the kernel sends `acqsig` only when the change is complete. A signal that comes after `exec` ends the session: "plasmalogin-helper exited with 63".
2. After that `Display::stop()` starts a new greeter at once. `startplasma-login-wayland` asks systemd to start `plasma-login-wayland.target` with the mode "fail". `plasma-login-kwin_wayland.service` of the last greeter is still stopping, systemd refuses, and the
   program only prints a warning and goes into its event loop. The screen stays black.

## What to change there

- For 1: set both signals to be ignored instead of a handler before `exec` (`SIG_IGN` stays over `exec`), or wait for `acqsig` itself before going on, or set the console back to `VT_AUTO`.
- For 2: ask with the mode "replace", or end with an error when the start was refused, so that the service tries again.

SDDM, from which this code comes, has the same function; we did not try it.
