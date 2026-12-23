#!/usr/bin/env python3
"""Are pictures of a tearing window refused when their buffer was pushed off the graphics card? The gentle test for KI-82: "the balloon".

  vramgentle.py run --out DIR [--plan tearing:A,tearing:B,tearing:A,tearing:B,vsync:A,vsync:B] [--hold 4] [--reserve-mib 0] [--pace 0.05]
                    [--step-mib-per-s 128] [--cap-mib N] [--after-sign-mib 0] [--at-first-sign "COMMAND ..."] [--no-top-up]
                    [--check-options]
  vramgentle.py report DIR
  vramgentle.py cap DIR       prints the --cap-mib for a later run: the largest level at which a tearing:A turn of DIR saw its first sign, plus 64. Prints nothing and
                              ends with 1 if no such turn saw a sign.

The heavy test (vramfull.py) fills the card with a Vulkan program that never pauses, and on the development PC that made KWin lose its graphics context and other
programs dump core. This one fills the card with a program that only holds memory (tgosbench/vramballoon.py): the kernel looks at its buffers before
the ordinary ones that have the same protection (dmem.low) and throws them away instead of copying them, it submits no work of its own (the kernel wipes its blocks on the card
when it makes and frees them), and it stops growing at the first sign (or --after-sign-mib later). A fullscreen window (tgosbench/wlframes.py) shows a
picture every --pace seconds, with tearing or at the monitor's refresh, and the compositor says when each one reached the screen.

A turn is MODE:ARM. MODE: `tearing` (the window asks KWin for tearing) or `vsync`. ARM: the setting dmem.low of the desktop's cgroup session.slice,
  A  0, as found (the run refuses to start with anything else)
  B  the whole card, set for the turn and put back after it (the fix D-206)
Where the balloon runs: in the scope tgos-ki82-balloon in a slice of its own, tgosvramtest.slice, directly below the user's manager and beside app.slice and session.slice.
The slice gets dmem.low = the whole card. Seen from there app.slice has the same and hands it down to its programs, so the balloon pushes none of them off the card;
session.slice in setting A has none. That is the relation of a game with the focus to the desktop. (Inside app.slice the PC's other programs would be unprotected.)
What it cannot prevent, in both settings: while the card is full, a program in app.slice that asks for more memory of the card may push out ANOTHER program of app.slice, because
those two are not protected against each other. So the desktop has to be idle during a run, and each program's part is watched (see ALARM).

One turn: start the window and wait for its pictures (in a tearing turn also for pictures without the VSYNC flag; if KWin does not tear, the turn is void and the run
ends, because going on would test nothing). Follow the journal. Start the slice, set its dmem.low and switch the accounting of video memory on for its scopes ("+dmem" in
cgroup.subtree_control); only then start the balloon, which allocates nothing until its own cgroup says how much of the card it holds. It fills fast to 256 MiB below
what is free, then grows by --step-mib-per-s to the cap = free + what session.slice holds - --reserve-mib (never more than --cap-mib; never more than in an earlier turn
of the run).
  A SIGN is KWin's "Atomic commit failed", the kernel's "pin failed" or "Failed to pin framebuffer", or no new picture for 2 s. The claim under test predicts the first of
    them, in tearing:A turns: one "Invalid argument" for each picture that was pushed out and then used for a tearing flip, each followed by a picture without tearing.
    It does not predict that the picture stands still. What would REFUTE it: a refused tearing flip whose new picture lay on the card (analyze.py in
    evidence/fixes/vram-full/tearing/ looks for that in the kernel's trace); no refusal although a picture that lay off the card was used for a tearing flip; or an "Invalid
    argument" in a tearing:B turn while the card was full. A tearing:A turn without a refusal in which the balloon only reached its cap refutes nothing: "not reached".
    At the first sign --at-first-sign is started once and the balloon is told to stop growing, with --after-sign-mib N only when it has grown N MiB further (or is at
    its level, or 2 x N / --step-mib-per-s seconds have passed). From then on the turn holds for --hold seconds. No sign is not an error: the turn
    holds for --hold seconds once the balloon is at its level, and the run goes on. The seconds count from the moment the balloon was told, or was seen at its
    level, and never from a clock reading of before: unless an alarm, a request to stop or the balloon's own end cuts the turn short, it holds at least --hold
    seconds, and on a busy PC longer.
  An ALARM is what must not happen: a refused command submission, a failed amdgpu_vm_validate(), a GPU reset or ring timeout, KWin losing its graphics context, a core
    dump of ANY program, kwin_wayland or Xwayland gone, Wine or Proton started, the window's program or the balloon ending by itself, a journal that can no longer be
    followed, app.slice's part of the card more than 64 MiB below what it was at the balloon's start, one program's part of it more than 16 MiB below while that program still
    runs, a changed dmem.low of the balloon's slice or of app.slice, or no new
    picture for 8 s. An alarm ends the balloon at once and ends the whole run. The journal since the RUN's begin and the process ids of its begin are looked at before every
    balloon, at the end of every turn and some seconds after the last one, so what happened between two turns counts too. An alarm that is found after the last turn is
    written into that turn's result.json.
Then the balloon is ended, the window stays for 3 more seconds (do pictures come again?), and everything is put back.

At ANY end (the normal one, an alarm, an error, Ctrl+C, a closed terminal) things go back in this order: the balloon first, because its memory is what hurts, then the
window, then dmem.low of session.slice, then the balloon's slice is stopped, and the journal's follower last; at the end of the run once more by name. When this program
is killed (SIGKILL), two helper processes do it: vramfull's guard puts dmem.low back, and a second one stops the two scopes and the slice. The balloon also ends by itself
when this program is gone, and in any case after its --seconds. SIGSTOP is the one thing nobody can handle: a balloon stopped with it keeps its memory until it is
continued or killed (systemctl --user kill --signal=SIGKILL tgos-ki82-balloon.scope). This program and the balloon ignore Ctrl+Z.
End a run with Ctrl+C or SIGTERM, never with SIGKILL and never by killing the whole systemd unit or scope it runs in: the two helpers are in the same cgroup and would die too. If
that happened: write session.slice's dmem.low back (`refusals` prints the command at the next start) and: systemctl --user stop tgos-vramgentle-window.scope tgosvramtest.slice

`run` ends with 0: every turn of the plan ran, with or without signs; 1: it could not run, or not go on (a sentence says why); 3: an alarm ended it; 4: a turn was void
(KWin did not tear), and the run ended; 130: somebody ended it. (2: the command line has an unknown or missing option.) Decide from the files and not from the code
alone: any result.json whose "alarm" is not null means that nothing more may be started.

Files: DIR/setup.json, and per turn DIR/NN-MODE-ARM/ with result.json, samples.csv (every 0.25 s), shown.csv (the pictures), balloon.csv (the balloon's log),
programs.txt, journal-errors.txt and at-first-sign.log. A turn that could not run has no result.json.

result.json, every field. Times named ..._monotonic are seconds of CLOCK_MONOTONIC, the clock of the kernel's trace; ..._utc is the same moment as ISO text.
  mode                  "tearing" or "vsync"
  arm                   "A" or "B"
  fill_to_mib           the level to which the balloon filled fast
  cap_mib               the level above which it never asked
  first_sign            null, or {kind: commit_failed, pin_failed or "no new picture for 2 s"; monotonic: when this program wrote it down, after the look and the
                        sample of that pass, so later than KWin's or the kernel's line; seconds_after_balloon_start; asked_mib, resident_mib: the balloon's level
                        then (asked for, and really on the card), from the last line of its log at that moment. It is not exactly the level at which the sign
                        came. The balloon takes the blocks of one tick and then writes its line, on a busy PC some time later, so the blocks that caused the
                        sign can be in the line after this one. And this program reads the journal's line later than it was written, so the level can be newer
                        too (on the PC in E-446: 16022 MiB written down, 15974 MiB in the log when KWin's line came)}. A sign can be written down only when
                        the balloon is being ended: when only the last look saw it, or when the pass that saw it also had an alarm or a request to stop. Its
                        monotonic is then not before times.balloon.end_monotonic, nobody was told, no command was started, and squeeze_and_hold does not begin with it
  after_sign_mib        the option --after-sign-mib
  asked_mib_at_signal   what the balloon had asked for when it was told to stop growing; null: it was not told. There was no sign, or the sign was written down
                        only when the balloon was being ended (see first_sign), or an alarm or a request to stop came before it was told
  alarm                 null, or what the alarm was, in words; "after the turn: ..." if it was found only after the last turn
  saturated_at_mib      null, or the level at which a new block got no room on the card
  hold_s                the option --hold
  counts                the journal's lines over the whole turn by vramfull.count_messages: pin_failed, commands_refused, commit_failed, xwayland_ended, commit_invalid,
                        commit_nomem; a null: the journal could not be read
  invalid_while_squeezed  how many "Invalid argument" lines KWin wrote between the end of the balloon's fast filling (256 MiB before the card is full) and the balloon's end; null: it
                        was not started. Only these count for the report's verdict
  card                  {total_mib, most_used_mib}: the card's size, and the most of it that all programs together used while the balloon was there
  void                  null, or why KWin did not tear (then the balloon was not started)
  stopped               null, or "somebody ended the test". What ends the test ends its programs too, so a program's end or silence that was noticed at that
                        moment is not called an alarm then, also if it had another cause; balloon.exit_code says how the balloon ended
  note                  null, or something unusual that is no alarm
  first_eviction        null, or {monotonic, seconds_after_balloon_start, asked_mib, session_mib}: the first sample in which session.slice held 8 MiB less than at the
                        start. session_mib is that sample's. monotonic and asked_mib are as for first_sign: when this program wrote it down, and the balloon's level
                        in the last line of its log at that moment, which this program reads anew then
  pictures              before, squeeze_and_hold, after: null or {begin_monotonic, end_monotonic, begin_utc, end_utc, pictures, pictures_per_s, longest_gap_s,
                        without_vsync: how many pictures were shown with tearing}; squeeze_and_hold_begins_with: null, "the first eviction", "the first sign" or
                        "the balloon's hold" (a sign that was written down only at the balloon's end begins nothing)
  memory                session and kwin, each {start_mib, least_mib, after_mib}: what session.slice and KWin held of the card at the balloon's start, at the least, and at the
                        end of the 3 s after it
  app_slice_mib         {start, least, end}: the same three for app.slice, which holds the PC's other programs
  times                 turn and balloon (null if not started), each {begin_monotonic, end_monotonic, begin_utc, end_utc}
  same_pids             {kwin_wayland, Xwayland}: true if the process ids at the turn's end are those of the RUN's start
  slice_gone            true if the cgroup folder of tgosvramtest.slice was gone after the turn
  balloon               {exit_code, top_asked_mib, top_resident_mib, last_phase}; exit_code is null if it was not started
  seen_live             how many lines of each kind the journal's follower saw (the names of PATTERNS)
  signs_without_balloon how many signs this program read before it knew the balloon's first log line with numbers, or after the balloon's end; they are not
                        acted on. A line is judged by when it is read, not by when the journal got it. So a line from just before the balloon that is read
                        only after the balloon's first line counts as first_sign and stops the balloon: the cautious side. The few MiB and the short time
                        in first_sign show such a case
  window_activated      whether the test's window was the active one at the end; null: not known
  at_first_sign         null, or {started_monotonic, exit_code, still_running, error} of --at-first-sign's command; null also when the first sign was written
                        down only at the balloon's end

The screen has to be on and unlocked. It needs no root and installs nothing. It never runs beside a game, vramfull.py or another vramgentle.py.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import queue
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import NamedTuple

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH))
import vramfull  # noqa: E402
from vramfull import Asked, CannotRun, Pc, Void  # noqa: E402

MIB = 1 << 20
BALLOON, WINDOW = "tgos-ki82-balloon", "tgos-vramgentle-window"          # the scopes' names are fixed, so that a leftover of an earlier run is found by its name
SLICE = "tgosvramtest.slice"             # the balloon's own; no dash in the name, which would put it into another slice
MODES, ARMS = ("tearing", "vsync"), ("A", "B")
PLAN = "tearing:A,tearing:B,tearing:A,tearing:B,vsync:A,vsync:B"
TICK = 0.1                              # seconds between two looks at the journal, the pictures and the balloon
SAMPLE = 0.25                           # seconds between two lines of samples.csv
WHO = 0.5                               # seconds between two readings of /proc (who is alive, did Wine start)
BEFORE = 2.0                            # seconds of pictures before the balloon starts
AFTER = 3.0                             # seconds the window stays after the balloon is gone
BETWEEN = 5.0                           # seconds between two turns
SIGN_STILL = 2.0                        # seconds without a new picture that are a sign
ALARM_STILL = 8.0                       # seconds without a new picture that are an alarm
HOLD_MOST = 7.0                         # the most that --hold and the growth after the first sign may take: a standstill of 8 s is an alarm
AFTER_SIGN_MOST = 256                   # the largest --after-sign-mib
HEADROOM = 256                          # MiB below what is free at which the fast filling ends
FILL_RATE = 4096                        # MiB per second of the balloon's fast filling
STEP_MOST = 1024                        # the largest --step-mib-per-s; vramballoon.py takes no more either
EVICTED = 8 * MIB                       # session.slice holds this much less than at the balloon's start: the first eviction
APP_FALL = 64 * MIB                     # app.slice holds this much less than at the balloon's start: an alarm
UNIT_FALL = 16 * MIB                    # and so is this much less of one program in it that still runs: half of one 4K picture
FULL = 32                               # fewer MiB free on the card than this: it was full
AT_END = 5.0                            # seconds after the last turn before the last look for harm: a core dump is written into the journal only when it has been processed
SPLIT = MIB                             # the slice may hold this much more than the balloon's scope before it counts as blocks charged to the wrong cgroup
WAIT_CHARGE = 10                        # seconds the balloon waits for the dmem.current of its own cgroup
SLICE_WAIT = 2.0                        # seconds this program waits for a started slice before it starts the balloon
BALLOON_GONE = 5.0                      # seconds after SIGTERM in which the balloon must be gone
BALLOON_SILENT = 5.0                    # seconds without a new line in the balloon's log that are an alarm
LATE = 15.0                             # seconds the balloon may need beyond its arithmetic to reach its level
STILL_RUNS = 10.0                       # seconds at the end of a turn after which --at-first-sign's command is reported as still running
SOMEBODY = "somebody ended the test"
SAMPLES = ("t", "vram", "gtt", "session", "kwin", "app", "load", "asked_mib", "resident_mib", "phase", "slice")          # the columns of samples.csv; load: the
                                        # balloon's memory on the card, by its scope; slice: by its slice
NOT_COUNTED = "the kernel's video-memory accounting was not switched on for the test's cgroup"
KERNEL_LOG = "this account cannot read the kernel's log, so the test could not see a failed pin or a refused submission"
COREDUMP = "fc2e22bc6ee647b6b90729ab34a250b1"          # the journal's MESSAGE_ID of "a process dumped core" (systemd's SD_MESSAGE_COREDUMP)

# What the journal's follower asks for: the kernel's lines, KWin's lines and systemd-coredump's lines, and nothing else of the journal. vramfull.count_messages finds
# the kernel's lines with -k (which is _TRANSPORT=kernel of this boot) and KWin's with _COMM=kwin_wayland; these are the same matches, joined by "+" (or).
MATCHES = ("_TRANSPORT=kernel", "+", "_COMM=kwin_wayland", "+", "SYSLOG_IDENTIFIER=systemd-coredump", "+", f"MESSAGE_ID={COREDUMP}")
JOURNAL = ("journalctl", "--follow", "--since=now", "--output=json", "--quiet", *MATCHES)
BLIND = "the journal since the run began cannot be read, so harm could not be seen"

# The lines that count: name, sign or alarm, who must have written the line (kernel, kwin, or any), what the line contains. The kernel's texts are those of Linux 7.3.6.
PATTERNS = (
    # KWin 6.8.4, drm_commit_thread.cpp, with any reason: "kwin_wayland_drm: Atomic commit failed: Invalid argument"
    ("commit_failed", "sign", "kwin", r"Atomic commit failed:"),
    # amdgpu_object.c "amdgpu: 00000000f1a2b3c4 pin failed"; amdgpu_dm_plane.c "[drm] *ERROR* Failed to pin framebuffer: -ENOMEM" (an older kernel: "-12")
    ("pin_failed", "sign", "kernel", r"pin failed|Failed to pin framebuffer"),
    # amdgpu_cs.c "amdgpu: Not enough memory for command submission!": a program's drawing was refused, which is where programs begin to fail
    ("commands_refused", "alarm", "any", r"Not enough memory for command submission"),
    # amdgpu_cs.c "amdgpu_vm_validate() failed.": a program's page tables could not be brought back
    ("vm_validate_failed", "alarm", "any", r"amdgpu_vm_validate\(\) failed"),
    # amdgpu_device.c "GPU reset begin!", "GPU reset(1) succeeded!", "VRAM is lost due to GPU reset!"; amdgpu_job.c "GPU Recovery Failed: -5", "Starting gfx_0.0.0 ring reset",
    # "Ring gfx_0.0.0 reset succeeded"
    ("gpu_reset", "alarm", "kernel", r"GPU reset|GPU Recovery|VRAM is lost|[Rr]ing \S+ reset|ring reset"),
    # amdgpu_job.c "ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=3" and "ring gfx_0.0.0 timeout, but soft recovered"
    ("ring_timeout", "alarm", "kernel", r"ring \S+ timeout"),
    # KWin: "A graphics reset of an unknown cause occurred." (seen on the development PC), and its other words for a graphics context that is lost or was reset
    # vulkan_device.cpp "Vulkan device lost!"
    ("context_lost", "alarm", "kwin", r"(?i)graphics reset|context (was |is |has been )?lost|context reset|GL_\w*CONTEXT_RESET|vulkan device lost"),
    # ttm_bo.c "Failed to find memory space for buffer 0x... eviction" and "Buffer eviction failed": the PC's memory has no room for what leaves the card
    ("eviction_failed", "alarm", "kernel", r"Failed to find memory space for buffer|Buffer eviction failed"),
    # KWin: "The X11 connection broke", with which every X11 program ends
    ("xwayland_ended", "alarm", "kwin", r"The X11 connection broke"),
    # systemd-coredump: "Process 1234 (name) of user 1000 dumped core.", for any program; its MESSAGE_ID counts whatever the text is, and so does a line that a dump begins
    ("dumped_core", "alarm", "any", r"dumped core|terminated abnormally with signal"),
)


def message(entry: dict) -> str | None:
    text = entry.get("MESSAGE")
    if isinstance(text, list):                                                # journalctl gives a message that is not UTF-8 as a list of bytes
        try:
            return bytes(text).decode(errors="replace")
        except (TypeError, ValueError):
            return None
    return text if isinstance(text, str) else None


def written_at(entry: dict) -> float | None:
    """When the journal got the line, in seconds of UTC."""
    try:
        return int(entry["__REALTIME_TIMESTAMP"]) / 1e6
    except (KeyError, TypeError, ValueError):
        return None


def classify(entry: dict) -> tuple[str, str] | None:
    """(name, sign or alarm) of one line of the journal as `journalctl -o json` gives it; None: the line says nothing here."""
    if entry.get("MESSAGE_ID") == COREDUMP:
        return "dumped_core", "alarm"
    if (text := message(entry)) is None:
        return None
    by = "kernel" if entry.get("_TRANSPORT") == "kernel" else "kwin" if entry.get("_COMM") == "kwin_wayland" else "other"
    for name, kind, who, pattern in PATTERNS:
        if who in ("any", by) and re.search(pattern, text):
            return name, kind
    return None


def journal_command() -> list[str]:
    return list(JOURNAL)


def journal_since(since: float) -> list[str]:
    return ["journalctl", f"--since=@{int(since)}", "--output=json", "--quiet", *MATCHES]


class Start(NamedTuple):
    """What the whole run is compared with."""
    utc: float
    kwin: list[int]
    xwayland: list[int]


def harm_in_the_journal(since: float) -> str | None:
    """The first line since then that is an alarm, in words. None: there is none. A journal that cannot be read is no good news."""
    try:
        r = subprocess.run(journal_since(since), capture_output=True, text=True, errors="replace", timeout=60)
        entries = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError, ValueError):
        return BLIND
    if r.returncode:
        return BLIND
    for entry in entries:
        at = written_at(entry)
        if (at is None or at >= since) and (found := classify(entry)) and found[1] == "alarm":
            return f"the journal has a line of the kind {found[0]}"
    return None


def harm(pc: Pc, start: Start) -> str | None:
    """What must not have happened since the run began, in words. The journal's follower lives for one turn only; this looks at the time between the turns too."""
    if bad := harm_in_the_journal(start.utc):
        return bad
    if any("systemd-coredum" == comm for comm in names(pc)):                  # 15 characters. The journal says "dumped core" only when this program is done
        return "a program is dumping core at this moment"
    kwin, xwayland, _ = who(pc)
    if not set(start.kwin) <= set(kwin):
        return "kwin_wayland's process is gone or another one"
    if not set(start.xwayland) <= set(xwayland):
        return "Xwayland's process is gone or another one"
    return None


def systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, errors="replace", timeout=30)


def scope_exists(name: str) -> bool:
    """Does systemd still have this scope, with programs in it or on its way in or out?"""
    r = systemctl("is-active", f"{name}.scope")
    state = r.stdout.strip()
    if state in ("inactive", "failed", "unknown"):                           # "inactive" is also the answer for a name that systemd does not know
        return False
    if r.returncode == 0 or state in ("active", "activating", "deactivating", "reloading", "refreshing", "maintenance"):
        return True
    raise CannotRun(f"systemd did not say whether {name}.scope exists (systemctl --user is-active: {state or r.stderr.strip() or r.returncode})")


def balloon_scope(name: str, slice_: str, *command: str) -> list[str]:
    """vramfull.scope with the slice as a parameter (that one always takes app.slice). `systemd-run --scope` becomes the command, so its process id is the program's."""
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--slice={slice_}", f"--unit={name}", "-p", f"MemoryMax={vramfull.PROGRAM_CAP}",
            "-p", "MemorySwapMax=0", "--", sys.executable, "-m", *command]


# ------------------------------------------------------------------------------------------------ the balloon's slice
def slice_folder(pc: Pc) -> Path:
    return pc.user / SLICE


def slice_units(pc: Pc) -> list[str]:
    """What is in the slice, by the kernel's folders. Empty: nothing, or no slice."""
    return sorted(p.name for p in slice_folder(pc).glob("*/"))


def stop_slice(pc: Pc) -> bool:
    """Stop the slice, with whatever is still in it. Is its folder gone? Never raises an error: it is one of the steps that put the PC back. An empty slice does not go
    away by itself, and its dmem.low stays in force as long as it is there."""
    try:
        systemctl("stop", SLICE)
    except (OSError, subprocess.SubprocessError):
        pass                                                                  # the folder decides
    return vramfull.comes_true(lambda: not slice_folder(pc).exists())


def clean_slice(pc: Pc) -> None:
    """Before a turn: no slice of an earlier one. An empty one is stopped, one with a unit in it is left alone and refused."""
    if units := slice_units(pc):
        raise CannotRun(in_use(units))
    if slice_folder(pc).exists() and not stop_slice(pc):
        raise CannotRun(f"the empty {SLICE} of an earlier run could not be stopped. Try: systemctl --user stop {SLICE}")


def in_use(units: list[str]) -> str:
    return f"{SLICE} of an earlier run still has something in it ({', '.join(units)}). End it first: systemctl --user stop {SLICE}"


def switch_on(pc: Pc) -> bool:
    """Give the slice its protection and have the kernel count the video memory of its scopes. True: both are in force. It may be called again and again.

    Only the SLICE's dmem.low is written, nothing on the balloon's scope: the kernel hands a cgroup's protection down to children that claim none of their own
    (kernel/cgroup/dmem.c calls page_counter_calculate_protection() with recursive_protection = true), and the scope is the slice's only child. Stopping a slice clears
    both values, so every turn sets them again. dmem.low comes first: the balloon may begin as soon as its own cgroup is counted."""
    group = slice_folder(pc)
    if pc.low(group) is None:                                                 # no slice yet, or no dmem files in it yet
        return False
    if not pc.low_is(group, pc.capacity):
        try:
            pc.set_low(group, pc.capacity)
        except OSError as e:
            raise CannotRun(f"dmem.low of {SLICE} could not be written ({e.strerror}), and without it the balloon's place among the cgroups is not the one this test needs") from None
    control = group / "cgroup.subtree_control"
    try:
        if "dmem" not in control.read_text().split():
            control.write_text("+dmem")
        return "dmem" in control.read_text().split()
    except OSError:                                                           # refused: somebody else may switch it on, and the balloon waits for that
        return False


def covers(pc: Pc, low: int | None) -> bool:
    """Is this dmem.low the whole card?"""
    return low is not None and (low == -1 or low >= pc.capacity)


def split(pc: Pc, scope: Path) -> int | None:
    """How many bytes the slice holds beyond the balloon's scope; None: one of them cannot be read. The two files are not read at the same moment, and the kernel changes the
    scope's number before the slice's, so a difference counts only if three readings in a row show it."""
    least = None
    for _ in range(3):
        whole, own = vramfull.region_value(slice_folder(pc) / "dmem.current", pc.region), vramfull.region_value(scope / "dmem.current", pc.region)
        if whole is None or own is None:
            return None
        least = whole - own if least is None else min(least, whole - own)
        if least <= SPLIT:
            break
    return least


def app_units(pc: Pc) -> dict[str, int]:
    """What each program's cgroup in app.slice holds of the card, in bytes."""
    held = {d.name: vramfull.region_value(d / "dmem.current", pc.region) for d in pc.app.glob("*/")}
    return {name: v for name, v in held.items() if v is not None}


def pushed_out(pc: Pc, start: dict[str, int]) -> str | None:
    """Did a program in app.slice that still runs lose memory of the card? app.slice's sum hardly falls when one of its programs takes the place of another. The program is not
    named: this text is published."""
    now = app_units(pc)
    for name, had in start.items():
        if name in now and had - now[name] > UNIT_FALL:
            try:
                if "populated 0" in (pc.app / name / "cgroup.events").read_text():          # it has ended, and its folder goes next
                    continue
            except FileNotFoundError:
                if not (pc.app / name).exists():
                    continue
            except OSError:
                pass
            return f"one program in app.slice lost memory of the card while it still ran (it held {had >> 20} MiB, now {now[name] >> 20})"
    return None


def trouble(pc: Pc, scope: Path, row: dict | None, app: int | None, app_start: int) -> tuple[str, bool] | None:
    """What is wrong with the balloon's place among the cgroups, and whether it is an alarm (else the turn just cannot run: nothing was pushed out yet). `row` is the
    balloon's last line, `app` what app.slice holds. None: nothing is wrong. Before its first line the balloon holds nothing, and the slice may still be on its way."""
    if row is None:
        return None
    grown, squeezed = row["asked_mib"] > 0, row["phase"] != "fill"
    if app is None:
        return "how much of the card app.slice holds can no longer be read", True
    if app < app_start - APP_FALL:
        return f"memory of a program in app.slice was pushed off the card (it held {app_start >> 20} MiB, now {app >> 20})", True
    if not covers(pc, low := pc.low(pc.app)):
        return f"dmem.low of app.slice is {low} and no longer the whole card, so the balloon could push the programs in it off the card", grown
    if not pc.low_is(slice_folder(pc), pc.capacity):
        return f"dmem.low of {SLICE} is {pc.low(slice_folder(pc))} and not the whole card any more", grown
    if (more := split(pc, scope)) is None:
        return f"{NOT_COUNTED} (dmem.current of {SLICE} or of the balloon's scope cannot be read)", squeezed
    if more > SPLIT:
        return f"{more >> 20} MiB of the balloon's memory were charged to {SLICE} and not to the balloon's own scope, so the balloon would push out its own blocks", squeezed
    return None


# The program that ends what is left when this one is killed. Like vramfull.GUARD it waits until the pipe from this program closes, in a session of its own. It also runs at
# a normal end, when nothing is left to stop.
SLICE_GUARD = """
import os, signal, subprocess, sys
if os.fork():
    os._exit(0)
os.setsid()
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(s, signal.SIG_IGN)
print("ready", flush=True)
sys.stdin.read()
subprocess.run(sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
"""


def stop_command() -> list[str]:
    return ["systemctl", "--user", "stop", f"{BALLOON}.scope", f"{WINDOW}.scope", SLICE]


def start_guard(program: str, *args: str) -> subprocess.Popen:
    guard = subprocess.Popen([sys.executable, "-I", "-c", program, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    if guard.stdout.readline() != b"ready\n":
        raise CannotRun("the program that puts things back at the end did not start")
    guard.wait()                                                              # its first half; the second one stays
    return guard


def finish_guard(guard: subprocess.Popen) -> None:
    guard.stdin.close()
    guard.stdout.read()                                                       # until it has ended


def all_of(*steps) -> None:
    """Every step runs, in this order, whatever an earlier one raises. The first error is raised when all are done."""
    first = None
    for step in steps:
        try:
            step()
        except BaseException as e:                                            # also a KeyboardInterrupt: the steps put the PC back
            first = first or e
    if first:
        raise first


class Tail:
    """The new whole lines of a file that another program is writing."""

    def __init__(self, path: Path):
        self.path, self.at, self.rest = path, 0, ""

    def lines(self) -> list[str]:
        try:
            with open(self.path, "rb") as f:
                f.seek(self.at)
                data = f.read()
        except OSError:
            return []
        self.at += len(data)
        *whole, self.rest = (self.rest + data.decode(errors="replace")).split("\n")
        return whole


class Follower:
    """The journal's new lines. One child (journalctl --follow) writes them into a pipe, a thread puts each into a queue, and `new` takes what is there and never waits."""

    def __init__(self, command: list[str], errors: Path):
        self.queue: queue.SimpleQueue = queue.SimpleQueue()
        with open(errors, "ab") as err:
            self.child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, text=True, bufsize=1, errors="replace")
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        try:
            for line in self.child.stdout:
                self.queue.put(line)
        except (OSError, ValueError):
            pass                                                              # the pipe was closed by stop()

    def new(self) -> list[dict]:
        out = []
        while True:
            try:
                line = self.queue.get_nowait()
            except queue.Empty:
                return out
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                out.append(entry)

    def alive(self) -> bool:
        return self.child.poll() is None

    def stop(self) -> None:
        if self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(5)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait(5)
        self.thread.join(2)
        if not self.thread.is_alive():
            self.child.stdout.close()


def who(pc: Pc) -> tuple[list[int], list[int], bool]:
    """(kwin_wayland's process ids, Xwayland's, is Wine or Proton running), from one reading of /proc."""
    kwin, xwayland, wine = [], [], False
    for comm in pc.proc.glob("[0-9]*/comm"):
        try:
            name = comm.read_text(errors="replace").strip()                     # a name is 15 bytes at most, cut also in the middle of a letter: not always text
        except OSError:
            continue
        if name == "kwin_wayland":
            kwin.append(int(comm.parent.name))
        elif name == "Xwayland":
            xwayland.append(int(comm.parent.name))
        wine = wine or name in vramfull.WINE
    return sorted(kwin), sorted(xwayland), wine


def names(pc: Pc) -> list[str]:
    out = []
    for comm in pc.proc.glob("[0-9]*/comm"):
        try:
            out.append(comm.read_text(errors="replace").strip())
        except OSError:
            continue
    return out


def other_runs(pc: Pc) -> list[int]:
    """The process ids of other runs of vramfull.py or vramgentle.py. A systemd-run is none: with --wait it is only the client that waits for the unit. That hides no
    real run, because a run is always a python process of its own with these arguments, also below systemd-run (with --scope, systemd-run itself becomes that process)."""
    out = []
    for path in pc.proc.glob("[0-9]*/cmdline"):
        pid = int(path.parent.name)
        try:
            args = path.read_bytes().split(b"\0")
        except OSError:
            continue
        if pid != os.getpid() and os.path.basename(args[0]) != b"systemd-run" and any(os.path.basename(a) in (b"vramfull.py", b"vramgentle.py") and b == b"run" for a, b in zip(args, args[1:])):
            out.append(pid)
    return sorted(out)


def render_node(pc: Pc) -> str | None:
    """The card's device for programs that only compute or hold memory, for example /dev/dri/renderD128."""
    names = sorted(p.name for p in (pc.card / "drm").glob("renderD[0-9]*")) if pc.card else []
    return f"/dev/dri/{names[0]}" if names else None


def problems(pc: Pc) -> list[str]:
    """vramfull's reasons not to start a turn, with another rule for the PC's memory. That test wants 8192 MiB of it, for a load that goes there. The balloon uses none, and
    what it pushes out is at most what session.slice holds of the card: twice that and 1024 MiB have to be available, and never less than 2048."""
    out = [p for p in pc.problems(0) if not re.match(r"Only \d+ MiB of the PC's memory are free", p)]          # 0: the balloon puts nothing of its own there
    if not pc.card:
        return out
    held = vramfull.region_value(pc.session / "dmem.current", pc.region) or 0          # not readable: `levels` refuses that
    want = max(2 * (held >> 20) + 1024, 2048)
    try:
        have = next(int(x.split()[1]) >> 10 for x in (pc.proc / "meminfo").read_text().splitlines() if x.startswith("MemAvailable:"))
    except (OSError, StopIteration, ValueError, IndexError):
        have = 0
    if have < want:
        out.append(f"Only {have} MiB of the PC's memory are available. {want} are wanted: what the balloon pushes off the card goes there.")
    return out


def kernel_log_readable() -> bool:
    """Does this account see the kernel's lines in the journal? If not, the follower would be blind to half of the signs and alarms, and nothing would say so."""
    try:
        r = subprocess.run(["journalctl", "-k", "-n", "1", "--output=json", "--quiet"], capture_output=True, text=True, errors="replace", timeout=30)
        entry = json.loads(r.stdout)                                          # one line, or it does not parse
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return isinstance(entry, dict) and entry.get("_TRANSPORT") == "kernel"


def refusals(pc: Pc) -> list[str]:
    """Why a run cannot start, in sentences. Empty: it can."""
    if p := problems(pc):
        return p
    out = []
    if not covers(pc, low := pc.low(pc.user)):
        out.append(f"dmem.low of {pc.user.name} is {low} and not the whole card ({pc.capacity}): neither the balloon's protection nor that of app.slice could be relied on.")
    if units := slice_units(pc):
        out.append(in_use(units) + ".")
    if (low := pc.low(pc.session)) != 0:
        out.append(f"dmem.low of session.slice is {'max' if low == -1 else low} and not 0, the setting this test starts from and puts back. Did an earlier run end without "
                   f"putting it back? Then restart the PC first, or: echo '{pc.low_line(0)}' > {pc.session / 'dmem.low'}")
    for name in (BALLOON, WINDOW):
        if scope_exists(name):
            out.append(f"The scope {name}.scope of an earlier run still exists. End it first: systemctl --user stop {name}.scope")
    if pids := other_runs(pc):
        out.append(f"vramfull.py or another vramgentle.py is running (process {', '.join(map(str, pids))}). Only one of these tests may run at a time.")
    if not who(pc)[0]:
        out.append("No kwin_wayland process was found. This test is for KWin on Wayland.")
    if render_node(pc) is None:
        out.append("The card has no render node (renderD*) in its drm folder, so the balloon has no device to open.")
    if not kernel_log_readable():
        out.append(KERNEL_LOG[0].upper() + KERNEL_LOG[1:] + ".")
    return out


def levels(pc: Pc, reserve_mib: int, cap_mib: int | None, run_cap: int | None) -> tuple[int, int]:
    """(fill_to, cap) in MiB, from what the card and session.slice hold now. `run_cap` is the cap of the earlier turns of this run: the cap never grows within a run."""
    total, used = vramfull.number(pc.card / "mem_info_vram_total"), vramfull.number(pc.card / "mem_info_vram_used")
    unprotected = vramfull.region_value(pc.session / "dmem.current", pc.region)
    if None in (total, used, unprotected):
        raise CannotRun("the card's memory or session.slice's part of it cannot be read (mem_info_vram_total, mem_info_vram_used, dmem.current)")
    free = (total - used) // MIB
    fill_to = free - HEADROOM
    cap = min(x for x in (free + unprotected // MIB - reserve_mib, cap_mib, run_cap) if x is not None)
    if fill_to < 0 or cap <= fill_to:
        raise CannotRun(f"the balloon's last level, {cap} MiB, is not above the level it fills to fast, {fill_to} MiB ({free} MiB are free, less {HEADROOM}). "
                        "Nothing would be squeezed. Give a larger --cap-mib or a smaller --reserve-mib, or close programs that use the card.")
    return fill_to, cap


def balloon_row(line: str) -> dict | None:
    """One line of the balloon's log: t_monotonic,phase,blocks,asked_mib,resident_mib,card_used_mib,refused. The balloon leaves resident_mib and card_used_mib empty
    when it could not read them; they are None then."""
    f = line.split(",")
    number = lambda text: round(float(text), 1) if text.strip() else None    # noqa: E731
    try:
        return {"t": float(f[0]), "phase": f[1].strip(), "blocks": int(f[2]), "asked_mib": round(float(f[3]), 1), "resident_mib": number(f[4]),
                "card_used_mib": number(f[5]), "refused": int(f[6])}
    except (IndexError, ValueError):
        return None


class Watch:
    """What is looked at ten times a second: the pictures, the balloon's log, the journal's new lines, and who is alive. The first alarm stays in `alarm`, the first
    sign since the balloon began to grow in `sign`."""

    def __init__(self, pc: Pc, follower: Follower, shown: Path, log: Path, window: subprocess.Popen, kwin: list[int], xwayland: list[int]):
        self.pc, self.follower, self.window, self.kwin, self.xwayland = pc, follower, window, kwin, xwayland
        self.pictures, self.log = Tail(shown), Tail(log)
        self.balloon: subprocess.Popen | None = None                          # while the balloon runs and was not yet ended by this program
        self.ended = False                                                    # it ended by itself with 0 (any other code is an alarm or `cannot`)
        self.started: float | None = None                                     # when the balloon was started
        self.since = time.monotonic()                                         # a standstill is counted from here or from the last picture
        self.last_picture: float | None = None
        self.row: dict | None = None                                          # the balloon's last line
        self.row_at: float | None = None                                      # when its last line was read
        self.first_row_at: float | None = None                                # and its first one: until then it waits for its cgroup and holds nothing
        self.cannot: str | None = None                                        # why the turn cannot go on, though nothing happened to anybody
        self.top = {"asked_mib": None, "resident_mib": None}
        self.saturated_at: float | None = None
        self.saturating = False
        self.seen = {name: 0 for name, *_ in PATTERNS}                        # the journal's lines by name, as they were read
        self.sign: str | None = None
        self.alarm: str | None = None
        self.squeezed_from: float | None = None                               # the balloon's first line after its fast filling, on the monotonic clock
        self.invalid_at: list[float] = []                                     # when KWin wrote "Invalid argument", in UTC
        self.other_signs = 0                                                  # lines that would be signs, read while nothing of the balloon was on the card
        self.who_at = 0.0

    def balloon_runs(self, balloon: subprocess.Popen, now: float) -> None:
        self.balloon, self.started, self.since = balloon, now, now

    def alarmed(self, text: str) -> None:
        if self.alarm is None:
            self.alarm = text

    def signed(self, text: str) -> None:
        if self.row is None or self.balloon is None:                         # nothing of the balloon is on the card yet, or it is gone: not its doing
            self.other_signs += 1
        elif self.sign is None:
            self.sign = text

    def read_log(self, now: float) -> None:
        """The balloon's new lines. `look` reads them before the journal's. The turn reads them once more when it has seen the first sign, so that the level it writes
        down is the last one that the balloon had logged at that moment."""
        for line in self.log.lines():
            if line.startswith("#"):
                if "saturated" in line:                                       # the level is in the balloon's next line; until that comes, its last one
                    self.saturating, self.saturated_at = True, self.row["asked_mib"] if self.row else None
            elif row := balloon_row(line):
                self.row, self.row_at, self.first_row_at = row, now, self.first_row_at or now
                if self.squeezed_from is None and row["phase"] != "fill":
                    self.squeezed_from = row["t"]
                if self.saturating:
                    self.saturating, self.saturated_at = False, row["asked_mib"]
                for key in self.top:
                    if row[key] is not None:
                        self.top[key] = max(row[key], self.top[key] or 0)

    def look(self, now: float) -> None:
        for line in self.pictures.lines():
            if line and not line.startswith("#"):
                try:
                    self.last_picture = float(line.partition(",")[0])
                except ValueError:
                    pass
        self.read_log(now)
        entries = self.follower.new()
        if entries and self.row is None:                                      # this program may have stood still since it read the log, and the balloon may have begun and brought
            self.read_log(now)                                                # these lines about: without its first line they would not count as signs, and it would grow on
        for entry in entries:
            if found := classify(entry):
                name, kind = found
                self.seen[name] += 1
                if name == "commit_failed" and "Invalid argument" in message(entry):
                    self.invalid_at.append(written_at(entry) or time.time())
                if kind == "alarm":
                    self.alarmed(f"the journal has a line of the kind {name}")
                else:
                    self.signed(name)
        still = now - max(self.last_picture or 0.0, self.since)
        if self.balloon is not None and self.row is not None:                 # only while the balloon is on the card: afterwards the turn's numbers say whether pictures came again
            if still > ALARM_STILL:
                self.alarmed(f"no new picture for {ALARM_STILL:g} s")
            elif still > SIGN_STILL and self.sign is None:
                self.sign = f"no new picture for {SIGN_STILL:g} s"
        if not Asked.stop:                                                    # what ends this test (Ctrl+C, a closed terminal) ends its programs too; that is no alarm
            gone, cannot, ended = [], None, False                             # what the children say; it counts only if nobody has ended the test by then (below)
            if not self.follower.alive():
                gone.append("cannot watch the journal: the program that follows it ended; see journal-errors.txt")
            if self.window.poll() is not None:
                gone.append("the window's program ended; see programs.txt")
            if self.balloon is not None:
                code = self.balloon.poll()                                    # asked once: it may end between two questions, and then each would hear something else
                if code == 4 and self.row is None:
                    cannot = NOT_COUNTED
                elif code == 0:
                    ended = True
                elif code is not None:
                    gone.append(f"the balloon ended by itself with exit code {code}; see programs.txt")
                elif self.row is None:
                    if now - self.started > WAIT_CHARGE + BALLOON_SILENT:
                        cannot = f"the balloon did not begin within {WAIT_CHARGE + BALLOON_SILENT:g} s; see programs.txt and balloon.csv"
                elif now - self.row_at > BALLOON_SILENT:
                    gone.append(f"the balloon wrote no line into its log for {BALLOON_SILENT:g} s")
            if not Asked.stop:                                                # asked again: Ctrl+C may have come between the first question and the children's answers
                for text in gone:
                    self.alarmed(text)
                self.cannot, self.ended = cannot or self.cannot, ended or self.ended
        if now - self.who_at >= WHO:
            self.who_at = now
            kwin, xwayland, wine = who(self.pc)
            if not set(self.kwin) <= set(kwin):
                self.alarmed("kwin_wayland's process is gone or another one")
            if not set(self.xwayland) <= set(xwayland):
                self.alarmed("Xwayland's process is gone or another one")
            if wine:
                self.alarmed("Wine or Proton was started")


def end_balloon(child: subprocess.Popen | None) -> None:
    """SIGTERM, at which the balloon gives everything back. If it is not gone in 5 s: SIGKILL, at which the kernel takes its memory, and the stop of its scope."""
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(BALLOON_GONE)
        return
    except subprocess.TimeoutExpired:
        pass
    child.kill()
    try:
        systemctl("stop", f"{BALLOON}.scope")
    except (OSError, subprocess.SubprocessError):
        pass                                                                  # the wait below decides
    try:
        child.wait(10)
    except subprocess.TimeoutExpired:
        raise CannotRun(f"the balloon (process {child.pid}) did not end after SIGTERM, SIGKILL and the stop of its scope; it may still hold the card's memory") from None


def end_window(child: subprocess.Popen | None) -> None:
    if child is not None:
        vramfull.end_programs([child])


def start_at_first_sign(command: str, folder: Path) -> dict:
    """Start --at-first-sign's command once, in a session of its own, with its output in the turn's folder. It is not waited for and never ended by this program: it may
    be a tool of root that puts a kernel setting back when it is done."""
    hook = {"child": None, "started_monotonic": round(time.monotonic(), 3), "error": None}
    try:
        with open(folder / "at-first-sign.log", "wb") as out:
            hook["child"] = subprocess.Popen(shlex.split(command), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    except (OSError, ValueError) as e:
        hook["error"] = f"it could not be started: {e.strerror if isinstance(e, OSError) and e.strerror else type(e).__name__}"
    return hook


def utc(seconds: float) -> str:
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).isoformat(timespec="milliseconds")


def write_whole(path: Path, text: str) -> None:
    """A reader sees the old file or the new one, never half of one."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


# ------------------------------------------------------------------------------------------------ one turn
def both_clocks() -> tuple[float, float]:
    """The monotonic clock and UTC at one moment: of three pairs the one that took the least time. This program may stand still between the two questions, and every
    time in UTC of the turn, and which of KWin's lines count as written during the squeeze, would be off by that."""
    pairs = []
    for _ in range(3):
        t = time.monotonic()
        utc = time.time()
        pairs.append((time.monotonic() - t, t, utc))
    _, t, utc = min(pairs)
    return t, utc


def turn(pc: Pc, n: int, mode: str, arm: str, folder: Path, o: argparse.Namespace, run_cap: int | None, before: int, start: Start) -> dict:
    clean_slice(pc)
    fill_to, cap = levels(pc, o.reserve_mib, o.cap_mib, run_cap)
    grow = fill_to / FILL_RATE + (cap - fill_to) / o.step_mib_per_s          # seconds the balloon needs to its level
    further = 2 * o.after_sign_mib / o.step_mib_per_s                         # the most seconds it may go on growing after the first sign
    kwin0, xwayland0 = start.kwin, start.xwayland                             # the run's, so that one that was replaced between two turns is seen
    folder.mkdir()
    t0, began = both_clocks()
    ahead = began - t0                                                        # UTC = monotonic + ahead
    shown, log = folder / "shown.csv", folder / "balloon.csv"
    env = {**os.environ, "PYTHONPATH": str(BENCH), "PYTHONDONTWRITEBYTECODE": "1"}
    kids: dict = {"window": None, "balloon": None}
    follower = watch = hook = None
    samples, sample_due = [], 0.0
    marks: dict = {}                                                          # the times of the phases, on the monotonic clock
    first_sign = first_eviction = hold_at = start_sample = after_sample = void = note = at_signal = None
    low_set = slice_started = sign_at_end = False
    start_units: dict[str, int] = {}
    group = slice_folder(pc) / f"{BALLOON}.scope"

    def sample(now: float, out) -> None:
        nonlocal sample_due, first_eviction
        if now < sample_due:
            return
        sample_due = now + SAMPLE
        s = {"t": round(now, 3), **pc.sample(group), "asked_mib": watch.row["asked_mib"] if watch.row else None, "resident_mib": watch.row["resident_mib"] if watch.row else None,
             "phase": watch.row["phase"] if watch.row else None, "slice": vramfull.region_value(slice_folder(pc) / "dmem.current", pc.region)}
        if watch.balloon is not None and watch.balloon.poll() is None and (wrong := trouble(pc, group, watch.row, s["app"], start_sample["app"])):
            if wrong[1]:
                watch.alarmed(wrong[0])
            else:
                watch.cannot = watch.cannot or wrong[0]
        if watch.balloon is not None and watch.row is not None and (lost := pushed_out(pc, start_units)):
            watch.alarmed(lost)
        samples.append(s)
        out.write(",".join("" if s[k] is None else str(s[k]) for k in SAMPLES) + "\n")
        if (first_eviction is None and watch.started is not None and watch.balloon is not None and s["session"] is not None and start_sample["session"] is not None
                and s["session"] <= start_sample["session"] - EVICTED):
            watch.read_log(time.monotonic())                                  # as for the first sign: the balloon's level by now, and the time of this moment and
            seen = time.monotonic()                                           # not of the pass's begin (`now` and the sample's own row are older by the look)
            first_eviction = {"monotonic": round(seen, 3), "seconds_after_balloon_start": round(seen - watch.started, 3),
                              "asked_mib": watch.row["asked_mib"] if watch.row else None, "session_mib": s["session"] >> 20}

    def sign_seen() -> dict:
        """The first sign, for the result: the balloon's level and the time of this moment."""
        watch.read_log(time.monotonic())                                      # the look read the balloon's log before the journal: its level by now, not the one of a moment before
        seen = time.monotonic()                                               # not the pass's `now`: the look and the sample took their time, on a busy PC much of it
        return {"kind": watch.sign, "monotonic": round(seen, 3), "seconds_after_balloon_start": round(seen - watch.started, 3),
                "asked_mib": watch.row["asked_mib"], "resident_mib": watch.row["resident_mib"]}

    def watch_for(seconds: float, out, whatever: bool = False) -> None:
        """Look and sample for so long. An alarm ends it early (not with `whatever`), and so does a request to stop."""
        end = time.monotonic() + seconds
        while (now := time.monotonic()) < end and not Asked.stop and (whatever or not watch.alarm):
            watch.look(now)
            sample(now, out)
            time.sleep(min(TICK, max(end - now, 0)))

    try:
        with open(folder / "programs.txt", "w") as out, open(folder / "samples.csv", "w", buffering=1) as csv:
            csv.write(",".join(SAMPLES) + "\n")
            if arm == "B":
                low_set = True
                pc.set_low(pc.session, pc.capacity)
            window_s = math.ceil(SLICE_WAIT + WAIT_CHARGE + BALLOON_SILENT + grow + LATE + further + 2 * HOLD_MOST + BEFORE + AFTER + 60)
            kids["window"] = subprocess.Popen(vramfull.scope(WINDOW, "tgosbench.wlframes", str(shown), "--seconds", str(window_s), "--fullscreen",
                                                             *(("--tearing",) if mode == "tearing" else ()), "--pace", str(o.pace)), env=env, stdout=out, stderr=out)
            not_offered = lambda: mode == "tearing" and kids["window"].poll() == 3          # noqa: E731
            if not vramfull.comes_true(lambda: pc.capped(pc.app / f"{WINDOW}.scope")):
                raise CannotRun(vramfull.NOT_OFFERED if not_offered() else
                                "the window's program did not start, or the limit on its memory is not in force (memory.max); see programs.txt")
            if not vramfull.comes_true(lambda: vramfull.read_shown(shown)[0]):
                raise CannotRun(vramfull.NOT_OFFERED if not_offered() else
                                "the pictures of the test's window are not shown: the screen is off or locked, or the window is hidden")
            if mode == "tearing" and (void := vramfull.no_tearing(shown)):
                raise Void
            follower = Follower(journal_command(), folder / "journal-errors.txt")
            watch = Watch(pc, follower, shown, log, kids["window"], kwin0, xwayland0)
            marks["before"] = [time.monotonic(), None]
            watch_for(BEFORE, csv)
            marks["before"][1] = time.monotonic()
            watch.look(marks["before"][1])                                    # the last pictures of these seconds, for the check below
            if not Asked.stop and not watch.alarm and (bad := harm(pc, start)):          # since the run began; from here on the follower sees it
                watch.alarmed(bad)
            if not Asked.stop and not watch.alarm:
                if watch.last_picture is None or watch.last_picture < marks["before"][0]:
                    raise CannotRun("the pictures of the test's window stopped before the balloon was started: is the screen locked, or the window hidden?")
                slice_started = True
                try:
                    systemctl("start", SLICE)
                except (OSError, subprocess.SubprocessError):
                    pass                                                      # starting the scope starts the slice too, and the loop below goes on trying
                vramfull.comes_true(lambda: switch_on(pc), SLICE_WAIT)
                if not covers(pc, low := pc.low(pc.app)):                     # looked at now, with the window up: the foreground booster changes these values
                    raise CannotRun(f"dmem.low of app.slice is {low} and not the whole card: the balloon could push the PC's other programs off the card")
                start_sample, start_units = pc.sample(), app_units(pc)
                if start_sample["app"] is None:
                    raise CannotRun("how much of the card app.slice holds cannot be read (dmem.current), so a program that is pushed off the card would not be seen")
                watch.look(time.monotonic())                                  # above all: is the journal still followed?
            if start_sample and not Asked.stop and not watch.alarm:
                seconds = math.ceil(WAIT_CHARGE + BALLOON_SILENT + grow + LATE + further + 2 * HOLD_MOST + 5)          # the balloon's own limit, later than anything this program waits for
                kids["balloon"] = subprocess.Popen(balloon_scope(BALLOON, SLICE, "tgosbench.vramballoon", "--device", render_node(pc), "--region", pc.region, "--fill-to", str(fill_to),
                                                                 "--then-to", str(cap), "--log", str(log), "--fill-mib-per-s", str(FILL_RATE), "--step-mib-per-s", str(o.step_mib_per_s),
                                                                 "--wait-charge", str(WAIT_CHARGE), "--seconds", str(seconds), *(("--no-top-up",) if o.no_top_up else ())),
                                                   env=env, stdout=out, stderr=out)
                marks["balloon"] = [time.monotonic(), None]
                watch.balloon_runs(kids["balloon"], marks["balloon"][0])
                signal_at = None                                              # (level, time) at which the balloon is told to stop growing, whichever comes first
                hold_end = None
                while True:
                    now = time.monotonic()
                    watch.look(now)
                    sample(now, csv)
                    if Asked.stop or watch.alarm:
                        break
                    if watch.saturated_at is not None and not watch.saturating and watch.saturated_at < fill_to:          # also what a charge to another cgroup looks like:
                        watch.cannot = watch.cannot or (          # the balloon closes such a block at once, so `trouble` hardly ever sees it
                            f"the balloon got no more of the card at {watch.saturated_at:.0f} MiB, below the {fill_to} MiB that were free for it: its blocks are not charged to its own "
                            "cgroup, or another program took the room. Nothing was squeezed")
                    if watch.cannot:
                        raise CannotRun(watch.cannot)
                    if watch.row is None:
                        switch_on(pc)                                     # in force already, unless the slice came only with the scope or somebody changed it
                    if first_sign is None and watch.sign:
                        first_sign = sign_seen()
                        signal_at = watch.row["asked_mib"] + o.after_sign_mib, first_sign["monotonic"] + further
                        if o.at_first_sign:
                            hook = start_at_first_sign(o.at_first_sign, folder)
                    if signal_at and (watch.row["asked_mib"] >= signal_at[0] or now >= signal_at[1] or watch.row["phase"] == "hold"):
                        kids["balloon"].send_signal(signal.SIGUSR1)       # stop growing
                        told = time.monotonic()                           # the hold counts from here and not from `now`, which is older by the look and the sample
                        signal_at, at_signal = None, watch.row["asked_mib"]
                        hold_at, hold_end = hold_at or told, told + o.hold
                    elif hold_end is None and watch.row and watch.row["phase"] == "hold":
                        hold_at = time.monotonic()                        # at its level, or saturated: no sign so far
                        hold_end = hold_at + o.hold
                    if hold_end is not None and time.monotonic() >= hold_end:          # asked anew: with `now` a slow pass would add its look and sample to the hold a second time
                        break
                    if watch.ended:                                       # as the look above saw it: a balloon that ended since then may have ended with an alarm's code
                        note = "the balloon ended by itself before the hold was over"
                        break
                    if hold_end is None and not signal_at and watch.first_row_at and now - watch.first_row_at > grow + LATE:
                        watch.alarmed(f"the balloon was not at its level {grow + LATE:.0f} s after it began")
                        break
                    time.sleep(TICK)
                marks["balloon"][1] = time.monotonic()
                sample_due = 0.0
                sample(marks["balloon"][1], csv)                          # once more, so that nothing that happened since the last sample is missed
                watch.look(time.monotonic())                              # and since the last look
                if first_sign is None and watch.sign:                     # no pass wrote it down: only this look saw it, or the pass that saw it left the loop for an alarm
                                                                          # or a request to stop. The balloon is ended now, so nobody is signalled and no command is started
                    first_sign, sign_at_end = sign_seen(), True
                watch.balloon = None                                      # from here on its end is this program's doing
                end_balloon(kids["balloon"])
                if kids["balloon"].returncode == 1 and not Asked.stop:
                    watch.alarmed("the balloon met an error at its end (exit code 1); see programs.txt")
                marks["after"] = [time.monotonic(), None]
                watch_for(AFTER, csv, whatever=True)
                marks["after"][1] = time.monotonic()
                after_sample = pc.sample()
    except Void:
        pass                                                              # the balloon was not started
    finally:                                                              # the balloon first: its memory is what hurts. Then the window, the setting, the slice, and the journal last.
        all_of(lambda: end_balloon(kids["balloon"]), lambda: end_window(kids["window"]), lambda: pc.set_low(pc.session, before) if low_set else None,
               lambda: stop_slice(pc) if slice_started else None, lambda: follower.stop() if follower else None)

    # ---- the turn's numbers; nothing of the test runs any more
    slice_gone = not slice_folder(pc).exists()
    end = time.monotonic()
    try:
        counts = vramfull.count_messages(began, time.time())
    except (OSError, subprocess.SubprocessError):
        counts = {name: None for name in vramfull.MESSAGES}                   # not known is not zero
    alarm = watch.alarm if watch else None
    for name, words in (("commands_refused", "a program's submission was refused"), ("xwayland_ended", "KWin wrote that Xwayland ended")):
        if counts[name]:
            alarm = alarm or f"{words} during the turn ({counts[name]} lines in the journal)"
    alarm = alarm or harm(pc, start)
    pictures, head = vramfull.read_pictures(shown)
    times = [t for t, _ in pictures]

    def span(begin: float | None, until: float | None) -> dict | None:
        if begin is None or until is None or until <= begin:
            return None
        s = vramfull.stillness(times, begin, until)
        return {"begin_monotonic": round(begin, 3), "end_monotonic": round(until, 3), "begin_utc": utc(begin + ahead), "end_utc": utc(until + ahead),
                "pictures": sum(begin < t < until for t in times), "pictures_per_s": s["pictures_per_s"], "longest_gap_s": s["longest_still_s"],
                "without_vsync": vramfull.tearing_pictures(pictures, begin, until)}

    # squeeze_and_hold begins with the first eviction or the first sign, whichever came first; without both, with the hold of a balloon that is at its level
    # (a sign that was written down only at the balloon's end is later than these seconds, and nothing begins with it)
    begin_sign = None if sign_at_end else first_sign
    squeeze = [x["monotonic"] for x in (first_eviction, begin_sign) if x] or ([round(hold_at, 3)] if hold_at else [])
    begins_with = (None if not squeeze else "the balloon's hold" if not (first_eviction or begin_sign) else
                   "the first eviction" if first_eviction and first_eviction["monotonic"] == min(squeeze) else "the first sign")

    def memory(name: str) -> dict:
        """What this cgroup held of the card: when the balloon started, at the least while it was there, and at the end of the seconds after it."""
        during = [s[name] for s in samples if s[name] is not None and "balloon" in marks and s["t"] >= marks["balloon"][0]]
        mib = lambda v: None if v is None else v >> 20                        # noqa: E731
        return {"start_mib": mib(start_sample[name]) if start_sample else None, "least_mib": mib(min(during)) if during else None,
                "after_mib": mib(after_sample[name]) if after_sample else None}

    app = memory("app")
    ours = marks.get("balloon")
    used = [s["vram"] for s in samples if s["vram"] is not None and ours and ours[0] <= s["t"] <= ours[1]]
    kwin1, xwayland1, _ = who(pc)
    if hook and hook["child"]:
        vramfull.comes_true(lambda: hook["child"].poll() is not None or Asked.stop, STILL_RUNS)          # looked at, never ended
    r = {"mode": mode, "arm": arm, "fill_to_mib": fill_to, "cap_mib": cap, "first_sign": first_sign, "after_sign_mib": o.after_sign_mib, "asked_mib_at_signal": at_signal, "alarm": alarm,
         "saturated_at_mib": watch.saturated_at if watch else None, "hold_s": o.hold, "counts": counts,
         "invalid_while_squeezed": sum(watch.squeezed_from is not None and watch.squeezed_from <= t - ahead <= ours[1] for t in watch.invalid_at) if ours else None,
         "card": {"total_mib": vramfull.number(pc.card / "mem_info_vram_total") // MIB, "most_used_mib": max(used) // MIB if used else None}, "void": void,
         "stopped": SOMEBODY if Asked.stop else None, "note": note, "first_eviction": first_eviction,
         "pictures": {"before": span(*marks.get("before", (None, None))),
                      "squeeze_and_hold": span(min(squeeze) if squeeze else None, marks["balloon"][1] if "balloon" in marks else None),
                      "after": span(*marks.get("after", (None, None))), "squeeze_and_hold_begins_with": begins_with},
         "memory": {"session": memory("session"), "kwin": memory("kwin")}, "app_slice_mib": {"start": app["start_mib"], "least": app["least_mib"], "end": app["after_mib"]},
         "times": {"turn": {"begin_monotonic": round(t0, 3), "end_monotonic": round(end, 3), "begin_utc": utc(t0 + ahead), "end_utc": utc(end + ahead)},
                   "balloon": ({"begin_monotonic": round(marks["balloon"][0], 3), "end_monotonic": round(marks["balloon"][1], 3), "begin_utc": utc(marks["balloon"][0] + ahead),
                                "end_utc": utc(marks["balloon"][1] + ahead)} if "balloon" in marks else None)},
         "same_pids": {"kwin_wayland": kwin1 == kwin0, "Xwayland": xwayland1 == xwayland0}, "slice_gone": slice_gone,
         "balloon": {"exit_code": kids["balloon"].returncode if kids["balloon"] else None, "top_asked_mib": watch.top["asked_mib"] if watch else None,
                     "top_resident_mib": watch.top["resident_mib"] if watch else None, "last_phase": watch.row["phase"] if watch and watch.row else None},
         "seen_live": watch.seen if watch else None, "signs_without_balloon": watch.other_signs if watch else 0,
         "window_activated": bool(head["activated"]) if "activated" in head else None,
         "at_first_sign": ({"started_monotonic": hook["started_monotonic"], "exit_code": hook["child"].poll() if hook["child"] else None,
                            "still_running": bool(hook["child"]) and hook["child"].poll() is None, "error": hook["error"]} if hook else None)}
    write_whole(folder / "result.json", json.dumps(r, indent=1) + "\n")
    return r


# ------------------------------------------------------------------------------------------------ the run
def plan(text: str) -> list[tuple[str, str]]:
    out = []
    for word in text.split(","):
        mode, _, arm = word.strip().partition(":")
        if mode not in MODES or arm not in ARMS:
            raise CannotRun(f"--plan has the turn '{word.strip()}'; a turn is tearing:A, tearing:B, vsync:A or vsync:B, and turns are joined by commas")
        out.append((mode, arm))
    return out


def gone(name: str) -> None:
    """The scope of a program that was ended is gone, or is stopped now. Raises if it stays."""
    if not vramfull.comes_true(lambda: not scope_exists(name)):
        systemctl("stop", f"{name}.scope")
        if not vramfull.comes_true(lambda: not scope_exists(name)):
            raise CannotRun(f"the scope {name}.scope did not end; it may still hold the card's memory. Try: systemctl --user kill --signal=SIGKILL {name}.scope")


def stop_leftover(name: str) -> None:
    if scope_exists(name):
        systemctl("stop", f"{name}.scope")


def run(pc: Pc, out: Path, o: argparse.Namespace) -> int:
    turns_planned = plan(o.plan)
    if p := refusals(pc):
        raise CannotRun(" ".join(p))
    out.mkdir(parents=True)
    before = pc.low(pc.session)
    start = Start(time.time(), *who(pc)[:2])
    write_whole(out / "setup.json", json.dumps({"made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "tool": "vramgentle", "kernel": os.uname().release, "capacity": pc.capacity,
                                               "session_low_before": before, "plan": o.plan, "hold": o.hold, "reserve_mib": o.reserve_mib, "pace": o.pace, "step_mib_per_s": o.step_mib_per_s,
                                               "fill_mib_per_s": FILL_RATE, "cap_mib": o.cap_mib, "after_sign_mib": o.after_sign_mib, "no_top_up": o.no_top_up, "at_first_sign": bool(o.at_first_sign)}, indent=1) + "\n")
    guard = start_guard(vramfull.GUARD, str(pc.session / "dmem.low"), pc.low_line(before))
    slice_guard = start_guard(SLICE_GUARD, *stop_command())
    cap, code, last = None, 0, None
    try:
        for n, (mode, arm) in enumerate(turns_planned):
            if n and (p := problems(pc)):
                print("The test stops here. " + " ".join(p), flush=True)
                code = 1
                break
            try:
                r = turn(pc, n, mode, arm, out / f"{n:02d}-{mode}-{arm}", o, cap, before, start)
            except (CannotRun, OSError, subprocess.SubprocessError) as e:
                if not n:
                    raise
                print(f"The test stops here. Turn {n + 1} could not run: {e}", flush=True)          # the turns before it are still reported below
                code = 1
                break
            cap, last = r["cap_mib"], (out / f"{n:02d}-{mode}-{arm}/result.json", r)
            sign = f"first sign {r['first_sign']['kind']} at {r['first_sign']['asked_mib']} MiB" if r["first_sign"] else "no sign"
            print(f"{n + 1}/{len(turns_planned)} {mode}:{arm}: {sign}, \"Invalid argument\" commits {r['counts'].get('commit_invalid')}, KWin's memory {r['memory']['kwin']['start_mib']} -> "
                  f"{r['memory']['kwin']['least_mib']} MiB" + (f", stopped: {r['stopped']}" if r["stopped"] else ""), flush=True)
            if not r["slice_gone"]:
                print(f"{SLICE} is still there after this turn. It is empty and harmless if nothing runs in it. To end it: systemctl --user stop {SLICE}", flush=True)
            if r["alarm"]:
                print(f"ALARM: {r['alarm']}. {'The balloon was ended at once' if r['times']['balloon'] else 'The balloon was not started'}. The test stops here, and no further turn starts.",
                      flush=True)
                code = 3
                break
            if r["void"]:
                print(f"This turn is void: {r['void']}. The test stops here, because going on would test nothing.", flush=True)
                code = 4
                break
            if Asked.stop:
                break
            for name in (BALLOON, WINDOW):
                gone(name)
            if n + 1 < len(turns_planned):
                vramfull.pause(BETWEEN)
            if Asked.stop:
                break
    finally:                                                                  # once more by name, in case a program of a turn outlived it; then the setting and the slice
        all_of(lambda: stop_leftover(BALLOON), lambda: stop_leftover(WINDOW), lambda: vramfull.put_back(pc, before, guard),
               lambda: stop_slice(pc) if slice_folder(pc).exists() else None, lambda: finish_guard(slice_guard))
    if last and not last[1]["alarm"]:                                         # everything is back. Did anything happen at the very end, or after it?
        vramfull.pause(AT_END)
        if bad := harm(pc, start):
            path, r = last
            r["alarm"], code = f"after the turn: {bad}", 3                    # into the file: whoever goes on decides from the files
            write_whole(path, json.dumps(r, indent=1) + "\n")
            print(f"ALARM: {r['alarm']}. Nothing more may be started.", flush=True)
    print(report(out))
    return 130 if Asked.stop else code


# ------------------------------------------------------------------------------------------------ the report, from the files only
def turns(folder: Path) -> list[tuple[str, dict | None]]:
    """Every turn's folder in its order, with its result. None: the turn was cut off (no result.json, or one that cannot be read)."""
    out = []
    for d in sorted(folder.glob("[0-9][0-9]-*-[AB]")):
        if d.is_dir() and d.name[3:-2] in MODES:
            try:
                r = json.loads((d / "result.json").read_text())
            except (OSError, ValueError):
                r = None
            out.append((d.name, r if isinstance(r, dict) else None))
    return out


def suggested_cap(folder: Path) -> int | None:
    """The largest level at which a tearing:A turn saw its first sign, plus 64 MiB. None: no such turn saw a sign."""
    at = [r["first_sign"]["asked_mib"] for name, r in turns(folder) if r and name[3:] == "tearing-A" and isinstance(r.get("first_sign"), dict)
          and isinstance(r["first_sign"].get("asked_mib"), (int, float))]
    return math.ceil(max(at)) + 64 if at else None


NOT_FULL = "the card was not full"


def why_not_counted(r: dict) -> str | None:
    """Why a turn without a refused commit says nothing. None: it counts."""
    card, saturated, during = r.get("card") or {}, r.get("saturated_at_mib") is not None, (r.get("pictures") or {}).get("squeeze_and_hold") or {}
    if not saturated and not (card.get("most_used_mib") is not None and card["total_mib"] - card["most_used_mib"] < FULL):
        return NOT_FULL
    if r.get("mode") == "tearing" and not during.get("without_vsync"):
        return "no picture was shown with tearing while the card was full"
    if r.get("arm") == "A" and not saturated:
        if r.get("mode") == "tearing":
            return "NOT REACHED: the balloon came to its last level while the desktop still had memory on the card, so KWin's pictures may never have left it. That is not \"no refusal\""
        if not r.get("first_eviction"):
            return "nothing of the desktop left the card"
    return None


def report(folder: Path) -> str:
    rows = turns(folder)
    head = ("turn", "mode", "arm", "first sign", "at MiB", "\"Invalid argument\" commits", "of them while the card was being squeezed", "\"Cannot allocate memory\" commits", "failed pins",
            "refused submissions", "most of the card in use, of (MiB)", "saturated at MiB", "torn pictures in squeeze_and_hold", "longest standstill in squeeze_and_hold (s)",
            "pictures per s: before, squeeze_and_hold, after", "KWin's memory, start -> least (MiB)", "alarm")
    L = [f"| {' | '.join(head)} |", "|" + "---|" * len(head)]
    notes, with_a, others = [], [], []
    for name, r in rows:
        i, mode, arm = int(name[:2]) + 1, name[3:-2], name[-1]
        if r is None:
            L.append(f"| {i} | {mode} | {arm} | cut off: the turn has no result |" + " |" * (len(head) - 4))
            notes.append(f"turn {i} was cut off and has no result.json")
            continue
        c, p, sign, card = r.get("counts") or {}, r.get("pictures") or {}, r.get("first_sign") or {}, r.get("card") or {}
        invalid, during = r.get("invalid_while_squeezed") if c.get("commit_invalid") is not None else None, p.get("squeeze_and_hold") or {}
        rate = ", ".join(str((p.get(x) or {}).get("pictures_per_s")) for x in ("before", "squeeze_and_hold", "after"))
        kwin = (r.get("memory") or {}).get("kwin") or {}
        L.append("| " + " | ".join(map(str, (i, mode, arm, sign.get("kind", "none"), sign.get("asked_mib", ""), c.get("commit_invalid"), invalid, c.get("commit_nomem"), c.get("pin_failed"),
                                             c.get("commands_refused"), f"{card.get('most_used_mib')} of {card.get('total_mib')}", "" if r.get("saturated_at_mib") is None else r["saturated_at_mib"],
                                             during.get("without_vsync"), during.get("longest_gap_s"), rate, f"{kwin.get('start_mib')} -> {kwin.get('least_mib')}", r.get("alarm") or ""))) + " |")
        if r.get("void"):
            notes.append(f"turn {i} is void and counts for nothing ({r['void']})")
            continue
        if r.get("alarm"):
            notes.append(f"turn {i} ended with an ALARM ({r['alarm']}), and the run ended with it")
        if r.get("stopped"):
            notes.append(f"turn {i} was stopped: {r['stopped']}")
        if r.get("note"):
            notes.append(f"turn {i}: {r['note']}")
        if (r.get("at_first_sign") or {}).get("still_running"):
            notes.append(f"turn {i}: the command of --at-first-sign was still running {STILL_RUNS:.0f} s after the turn; it was left alone")
        if (r.get("at_first_sign") or {}).get("error"):
            notes.append(f"turn {i}: the command of --at-first-sign did not run ({r['at_first_sign']['error']})")
        if r.get("after_sign_mib") and sign.get("asked_mib") is not None and r.get("asked_mib_at_signal") is not None:
            notes.append(f"turn {i}: after the first sign the balloon grew {r['asked_mib_at_signal'] - sign['asked_mib']:g} MiB of the {r['after_sign_mib']} asked for (its last level bounds it)")
        if invalid is not None and c["commit_invalid"] > invalid:
            notes.append(f"turn {i}: {c['commit_invalid'] - invalid} \"Invalid argument\" lines came before the squeeze or after it, and are not counted below")
        why = why_not_counted(r)
        if why and c.get("commit_invalid") is not None and (not invalid or (arm == "B" and why == NOT_FULL)):
            notes.append(f"turn {i} ({mode}:{arm}) is not counted below: {why}")
            continue
        (with_a if (mode, arm) == ("tearing", "A") else others).append((i, f"{mode}:{arm}", invalid))
    L.append("")
    if not with_a:
        L.append("No tearing:A turn has a result that counts, so this run says nothing about commits refused with \"Invalid argument\" while the desktop is unprotected.")
    elif any(v is None for *_, v in with_a):
        L.append("The journal could not be read in every tearing:A turn, so it is not known whether each of them had commits refused with \"Invalid argument\".")
    elif all(v > 0 for *_, v in with_a):
        L.append(f"Every tearing:A turn that counts ({len(with_a)}) had commits refused with \"Invalid argument\".")
    else:
        L.append("NOT every tearing:A turn had commits refused with \"Invalid argument\": " + ", ".join(f"turn {i} had none" for i, _, v in with_a if not v) + ".")
    if not others:
        L.append("No tearing:B or vsync turn has a result that counts, so nothing is compared.")
    elif any(v is None for *_, v in others):
        L.append("The journal could not be read in every tearing:B and vsync turn, so it is not known whether they were free of such commits.")
    elif not any(v for *_, v in others):
        L.append(f"Every tearing:B and vsync turn that counts ({len(others)}) had none.")
    else:
        L.append("NOT every tearing:B and vsync turn was free of them: " + ", ".join(f"turn {i} ({what}) had {v}" for i, what, v in others if v) + ".")
    return "\n".join(L + (["", "Notes: " + "; ".join(notes) + "."] if notes else [])) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The gentle test for KI-82: are a tearing window's pictures refused once the card is full? A balloon fills the card and stops at the first sign. "
                                 "Expected: single refused commits, each followed by a picture without tearing; not a picture that stands still. What would refute the explanation is in the file's first comment.")
    sub = ap.add_subparsers(dest="what", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--plan", default=PLAN, help="the turns, MODE:ARM joined by commas; MODE tearing or vsync, ARM A (dmem.low 0) or B (the whole card)")
    r.add_argument("--hold", type=float, default=4, help=f"seconds a turn holds once the balloon was told to stop growing, or is at its level; with 2 x --after-sign-mib / "
                   f"--step-mib-per-s at most {HOLD_MOST:.0f}")
    r.add_argument("--reserve-mib", type=int, default=0, help="how much of what session.slice holds the balloon never asks for; KWin's idle picture is the last to leave the card, so a "
                   "reserve can end a turn just short of it")
    r.add_argument("--pace", type=float, default=0.05, help="seconds between two pictures of the window")
    r.add_argument("--step-mib-per-s", type=int, default=128, help="how fast the balloon grows after the fast filling")
    r.add_argument("--cap-mib", type=int, help="the balloon's last level is never above this; see `cap`")
    r.add_argument("--after-sign-mib", type=int, default=0, metavar="N", help=f"the balloon grows N MiB further after the first sign before it is told to stop; at most {AFTER_SIGN_MOST}")
    r.add_argument("--at-first-sign", metavar="COMMAND", help="started once per turn at its first sign, not waited for; its output goes to at-first-sign.log")
    r.add_argument("--no-top-up", action="store_true", help="the balloon takes no memory that becomes free while it holds")
    r.add_argument("--check-options", action="store_true", help="only say whether these options are allowed (exit code 0 or 1); nothing is started and nothing is read")
    sub.add_parser("report").add_argument("folder", type=Path)
    sub.add_parser("cap").add_argument("folder", type=Path)
    a = ap.parse_args(argv)
    try:
        if a.what in ("report", "cap") and not a.folder.is_dir():
            raise CannotRun(f"{a.folder} is not a folder")
        if a.what == "report":
            print(report(a.folder))
            return 0
        if a.what == "cap":
            if (cap := suggested_cap(a.folder)) is None:
                return 1
            print(cap)
            return 0
        if (not 0 < a.hold <= HOLD_MOST or a.reserve_mib < 0 or not 0 <= a.pace <= 0.5 or not 1 <= a.step_mib_per_s <= STEP_MOST or (a.cap_mib is not None and a.cap_mib < 1)
                or not 0 <= a.after_sign_mib <= AFTER_SIGN_MOST):
            raise CannotRun(f"give --hold above 0 and at most {HOLD_MOST:.0f}, --reserve-mib 0 or more, --pace 0 to 0.5, --step-mib-per-s 1 to {STEP_MOST}, --cap-mib 1 or more, and "
                            f"--after-sign-mib 0 to {AFTER_SIGN_MOST}")
        if (longest := a.hold + 2 * a.after_sign_mib / a.step_mib_per_s) > HOLD_MOST:
            raise CannotRun(f"--hold + 2 x --after-sign-mib / --step-mib-per-s is {longest:g} s, and at most {HOLD_MOST:.0f} are allowed: a picture that stands still for "
                            f"{ALARM_STILL:.0f} s is an alarm")
        if a.at_first_sign is not None:
            try:
                words = shlex.split(a.at_first_sign)
            except ValueError:
                words = []
            if not words:
                raise CannotRun("--at-first-sign is not a command line: it is empty, or a quote in it is not closed")
        plan(a.plan)
        if a.check_options:
            return 0
        pc = Pc()
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, vramfull.ask_to_stop)
        signal.signal(signal.SIGTSTP, signal.SIG_IGN)                         # Ctrl+Z would leave dmem.low changed and the card full. The window and the journal's follower inherit it
        return run(pc, a.out, a)
    except (CannotRun, OSError, subprocess.SubprocessError) as e:
        print(f"vramgentle: {e}", file=sys.stderr)
        return 1 if a.what == "run" else 2


if __name__ == "__main__":
    sys.exit(main())
