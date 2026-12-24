"""A graphics card that stopped responding: src/tgos/graphics.py, and what `tgos why` makes of it (E-580, D-291).

The lines are the drivers' own texts in the source of the image's kernel (7.3.9) and of NVIDIA's open modules 620.85.02, or from public reports at gitlab.freedesktop.org/drm/amd (by number).
None is from a PC with TGOS. evidence/fixes/graphics-hangs/README.md says what was checked against how many of them."""
from __future__ import annotations

import copy
import io
import json
import os
import re
import subprocess
import sys
import time
import types

import pytest
from test_crash_notice import crash, found, pc as crashed_pc  # noqa: F401 - a fixture
from test_why_game import ALL, ENTRIES, OPEN, REPO, T0, Pc, epic_lines, hung, pc, stamp  # noqa: F401 - pc is a fixture

from tgos import gamelogs as L
from tgos import graphics as C
from tgos import problems as P
from tgos import whygame as W
from tgos.dashboard import notice, simple

STAYS_BLACK = C.RESTART.split(". ", 1)[1]       # what is left of it for the list, when the summary has said the first sentence

AMD, I915, XE, NV = "amdgpu 0000:03:00.0: ", "i915 0000:00:02.0: [drm] ", "xe 0000:03:00.0: [drm] ", "NVRM: Xid (PCI:0000:01:00): "
BOOT, OLD = "1" * 32, "2" * 32

PART = [AMD + x for x in ("Dumping IP State", "Dumping IP State Completed", "[drm] AMDGPU device coredump file has been created", "ring gfx_0.0.0 timeout, signaled seq=2698804, emitted seq=2698806",
                          " Process BLUE PRINCE.exe pid 5000 thread dxvk-submit pid 5051", "Starting gfx_0.0.0 ring reset", "Ring gfx_0.0.0 reset succeeded", "[drm] device wedged, but no recovery needed")]
WHOLE = [AMD + x for x in ("ring gfx_0.0.0 timeout, signaled seq=5, emitted seq=7", " Process WoWClassic.exe pid 5000 thread dxvk-submit pid 5051", "Starting gfx_0.0.0 ring reset", "MES(1) failed to respond to msg=RESET",
                           "Ring gfx_0.0.0 reset failed", "GPU reset begin!. Source:  1", "MODE1 reset", "GPU mode1 reset", "GPU reset succeeded, trying to resume", "VRAM is lost due to GPU reset!", "GPU reset(1) succeeded!",
                           "[drm] device wedged, but no recovery needed")]
ASLEEP = [AMD + x for x in ("resume of IP block <gfx_v12_0> failed -110", "amdgpu_device_ip_resume failed (-110).")]
BACK = [AMD + f"ring {x} uses VM inv eng {i} on hub 0" for i, x in enumerate(("gfx_0.0.0", "comp_1.0.0"))]
RM_INIT = "NVRM: GPU 0000:01:00.0: RmInitAdapter failed! (0x62:0x65:2028)"
WEDGED = I915 + "*ERROR* GT0: Failed to initialize GPU, declaring it wedged!"
DEAD = [AMD + x for x in ("ring gfx_0.0.0 timeout, signaled seq=5, emitted seq=7", "Ring gfx_0.0.0 reset failed", "GPU reset begin!. Source:  1", "resume of IP block <smu> failed -62", "GPU reset end with ret = -62",
                          "GPU Recovery Failed: -62")]
CASES = [       # name, lines, (state, card, all, video, screen), names
    ("one part of the card (#5798)", PART, ("recovered", False, False, False, False), [("BLUE PRINCE.exe", 5000)]),
    ("the whole card (#5732)", WHOLE, ("recovered", True, True, False, False), [("WoWClassic.exe", 5000)]),
    ("a card that does not come back (#6202)", DEAD, ("failed", True, False, False, False), []),
    ("the reset succeeds and then the test of it fails", WHOLE[:8] + [AMD + "GPU reset succeeded, trying to resume", AMD + "ib ring test failed (-110)."], ("open", True, False, False, False), [("WoWClassic.exe", 5000)]),
    ("a card that is gone from the bus (#6126)", [AMD + "device lost from bus!"], ("failed", True, False, False, False), []),
    ("a small chip in the processor keeps its memory (#6166)", [x for x in WHOLE if "VRAM" not in x], ("recovered", True, False, False, False), [("WoWClassic.exe", 5000)]),
    ("a restart, and then no picture (#6160)", WHOLE + [AMD + "[drm] *ERROR* [CRTC:77:crtc-0] flip_done timed out"], ("recovered", True, True, False, True), [("WoWClassic.exe", 5000)]),
    ("a picture that was on its way when the card stopped", WHOLE[:7] + [AMD + "[drm] *ERROR* [CRTC:77:crtc-0] flip_done timed out"] + WHOLE[7:], ("recovered", True, True, False, False), [("WoWClassic.exe", 5000)]),
    ("another program's page fault after it, in the same words", [PART[3], AMD + " Process firefox pid 9 thread firefox:cs0 pid 10", PART[6], AMD + "[gfxhub] page fault (src_id:0 ring:24 vmid:7 pasid:14)", PART[4]],
     ("recovered", False, False, False, False), [("firefox", 9)]),
    ("only the part for video (#6158)", [AMD + "ring vcn_unified_0 timeout, signaled seq=3, emitted seq=5", AMD + " Process spectacle pid 9 thread spectacle:cs0 pid 10", AMD + "Ring vcn_unified_0 reset succeeded"],
     ("recovered", False, False, True, False), [("spectacle", 9)]),
    ("an old card that only stopped a shader (#6294)", [AMD + "ring comp_1.2.0 timeout, but soft recovered"], ("recovered", False, False, False, False), []),
    ("the older form of the lines", ["[drm] amdgpu 0000:03:00.0: nothing"] + [x.replace(AMD, AMD + "amdgpu: ") for x in WHOLE], ("recovered", True, True, False, False), [("WoWClassic.exe", 5000)]),
    ("up to the RX 500, a part of the card", [AMD + "ring gfx timeout, signaled seq=100, emitted seq=102", AMD + " Process game.exe pid 5000 thread dxvk-submit pid 5051", AMD + "Starting gfx_v8_0 IP block soft reset",
                                              AMD + "Successful gfx_v8_0 IP block soft reset", AMD + "[drm] device wedged, but no recovery needed"], ("recovered", False, False, False, False), [("game.exe", 5000)]),
    ("up to the RX 500, and that did not help", [AMD + "ring gfx timeout, signaled seq=100, emitted seq=102", AMD + "Starting gfx_v8_0 IP block soft reset", AMD + "Failed gfx_v8_0 IP block soft reset: -110"],
     ("open", False, False, False, False), []),
    ("i915, one engine", [I915 + "Resetting rcs0 for preemption time out", I915 + "game.exe[5000] context reset due to GPU hang", I915 + "GPU HANG: ecode 12:1:84dffffb, in game.exe [5000]"],
     ("recovered", False, False, False, False), [("game.exe", 5000)]),
    ("i915, the whole chip", [I915 + "GPU HANG: ecode 12:1:84dffffb, in game.exe [5000]", I915 + "GT0: Resetting chip for stopped heartbeat on rcs0"], ("recovered", True, False, False, False), [("game.exe", 5000)]),
    ("i915, lost", [I915 + "GT0: Resetting chip for stopped heartbeat on rcs0", I915 + "*ERROR* GT0: Failed to reset chip", I915 + "device wedged, needs recovery"], ("failed", True, False, False, False), []),
    ("xe, one engine", [XE + "Tile0: GT0: Engine reset: engine_class=rcs, logical_mask: 0x1, guc_id=6, state=0x1", XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in game.exe [5000]"],
     ("recovered", False, False, False, False), [("game.exe", 5000)]),
    ("xe, a job of the driver's own", [XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in no process [-1]", XE + "Tile0: GT0: reset started", XE + "Tile0: GT0: reset done"],
     ("recovered", True, False, False, False), []),
    ("xe, a program with a name like that", [XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in reset failed ( [5000]"], ("recovered", False, False, False, False), [("reset failed (", 5000)]),
    ("xe, lost", [XE + "Tile0: GT0: reset started", XE + "*ERROR* Tile0: GT0: reset failed (-ETIMEDOUT)", XE + "*ERROR* CRITICAL: Xe has declared device 0000:03:00.0 as wedged.\nIOCTLs and executions are blocked."],
     ("failed", True, False, False, False), []),
    ("NVIDIA, one program", [NV + "109, pid=5000, name=game.exe, channel 0x0000001a, errorString CTX SWITCH TIMEOUT, Info 0x2c011"], ("recovered", False, False, False, False), [("game.exe", 5000)]),
    ("NVIDIA, a program without a name", [NV + "31, pid='<unknown>', name=<unknown>, channel 0x1, intr 1. MMU Fault"], ("recovered", False, False, False, False), []),
    ("NVIDIA, gone from the bus", [NV + "79, GPU has fallen off the bus."], ("failed", True, True, False, False), []),
    ("NVIDIA, its firmware does not answer", [NV + "119, Timeout after 6s of waiting for RPC response from GPU0 GSP!"], ("open", True, False, False, False), []),
    ("NVIDIA, and then it asks for a restart", [NV + "119, pid=5000, name=game.exe, Timeout after 6s of waiting for RPC response from GPU0 GSP!", NV + "154, GPU recovery action changed from 0x0 (None) to 0x2 (Node Reboot)"],
     ("failed", True, True, False, False), [("game.exe", 5000)]),
    ("NVIDIA, its driver asks for a restart, and a program fails after that", [NV + "119, pid=5000, name=game.exe, Timeout after 6s of waiting for RPC response from GPU0 GSP!",
     NV + "154, GPU recovery action changed from 0x0 (None) to 0x1 (GPU Reset Required)", NV + "109, pid=5000, name=game.exe, channel 0x1"], ("failed", True, True, False, False), [("game.exe", 5000)]),
    ("xe, lost, and its other part comes back", [XE + "*ERROR* CRITICAL: Xe has declared device 0000:03:00.0 as wedged.", XE + "Tile0: GT1: reset done"], ("failed", True, False, False, False), []),
    ("a card that does not start again (E-120)", ASLEEP, ("failed", True, False, False, False), []),
    ("a card that does not start again at once", ASLEEP + BACK, ("recovered", True, False, False, False), []),
    ("a restart that works at the second try", WHOLE[:9] + ASLEEP[:1] + [AMD + "GPU reset end with ret = -110"] + WHOLE[5:], ("recovered", True, True, False, False), [("WoWClassic.exe", 5000)]),
    ("a restart that fails is not a wake-up", DEAD[:4] + BACK, ("open", True, False, False, False), []),
    ("i915, not back after a sleep", [I915.replace("[drm] ", "") + "Failed to re-initialize GPU[0], declaring it wedged!"], ("failed", True, False, False, False), []),
    ("xe, not back after a sleep", [XE + "*ERROR* Tile0: GT0: resume failed (-ETIMEDOUT)"], ("failed", True, False, False, False), []),
    ("xe, not back when it was needed", [XE + "*ERROR* Tile0: GT1: runtime resume failed (-ETIMEDOUT)"], ("failed", True, False, False, False), []),
    ("NVIDIA, one program, and one try that failed", [NV + "109, pid=5000, name=game.exe, channel 0x1", RM_INIT], ("recovered", False, False, False, False), [("game.exe", 5000)]),
    ("NVIDIA, its firmware does not answer, and it can't be started", [NV + "119, Timeout after 6s of waiting for RPC response from GPU0 GSP!", RM_INIT], ("failed", True, False, False, False), []),
    ("NVIDIA, and then no picture", [NV + "109, pid=5000, name=game.exe, channel 0x1", "nvidia-modeset: ERROR: GPU:0: Idling display engine timed out: 0x0000c67d:0:0:417"], ("recovered", False, False, False, True), [("game.exe", 5000)]),
]
NOTHING = [AMD + "[gfxhub] page fault (src_id:0 ring:24 vmid:7 pasid:14)", AMD + " Process kwin_wayland pid 9 thread kwin_wayla:cs0 pid 10", AMD + "[drm] *ERROR* flip_done timed out", AMD + "GPU reset(1) succeeded!",
           AMD + "Ring gfx_0.0.0 reset succeeded", AMD + " Process GPU reset begin pid 77 thread GPU reset begin pid 77", NV + "154, GPU recovery action changed from 0x1 (PF FLR) to 0x0 (None)", NV + "45, pid=5, name=x, Ch 00000008", "nvidia-modeset: ERROR: GPU:0: Idling display engine timed out: 1",
           BACK[0], RM_INIT, WEDGED, I915 + "*ERROR* Failed to initialize GPU, declaring it wedged!", XE + "*ERROR* PF: VF2 resume failed!", "NVRM: rm_init_adapter failed, device minor number 0", AMD + "SMU is resuming...", "PM: suspend exit",
           "ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2", "wlan0: amdgpu 0000:03:00.0: ring gfx timeout", "usb 1-2: reset high-speed USB device", ""]


def rows(lines, at=T0, boot=BOOT, step=0.1):
    return [C.Row(at + i * step, x, boot) for i, x in enumerate(lines)]


def kernel(*groups, rc=0, last=None, units=()):
    """A stand-in for journalctl with these records of the kernel: it honours the time, the order and the number of lines that are asked for. `last`: when each start's journal ends. `units`: systemd's records, with
    the number that says what kind they are in front of the text."""
    asked = []

    def run(argv, **k):
        asked.append(argv)
        opt = dict(x[2:].split("=", 1) for x in argv if x.startswith("--") and "=" in x)
        one = lambda r: json.dumps({"MESSAGE": r.text, "__REALTIME_TIMESTAMP": str(int(r.at * 1e6)), "_BOOT_ID": r.boot})  # noqa: E731
        if "boot" in opt:
            out = [one(C.Row(last[opt["boot"]], "the last record", opt["boot"]))] if last and opt["boot"] in last else []
        elif "_TRANSPORT=kernel" not in argv and "grep" not in opt:
            out = []                                          # no crash
        elif "_TRANSPORT=kernel" not in argv:
            boot, kinds = next((x[9:] for x in argv if x.startswith("_BOOT_ID=")), None), {x[11:] for x in argv if x.startswith("MESSAGE_ID=")}
            out = [one(C.Row(r.at, r.text[33:], r.boot)) for r in units if int(opt["since"][1:]) <= r.at <= int(opt["until"][1:]) and boot in (None, r.boot) and r.text[:32] in kinds and re.search(opt["grep"], r.text[33:])][:int(opt["lines"])]
        else:
            boots, few = {x[9:] for x in argv if x.startswith("_BOOT_ID=")}, any(x.startswith("PRIORITY=") for x in argv)
            out = [one(r) for r in sorted((r for g in groups for r in g), key=lambda r: r.at) if int(opt["since"][1:]) <= r.at <= int(opt["until"][1:])
                   and (not boots or r.boot in boots) and not (few and re.search("succeeded|uses VM inv eng|PM: suspend exit", r.text))]          # these only inform
            if "grep" in opt:
                out = [x for x in out if re.search(opt["grep"], json.loads(x)["MESSAGE"])]
            n = int(opt["lines"])                             # "+5" are the first five
            if rc == 0 and "grep" in opt and not out:
                return types.SimpleNamespace(returncode=1, stdout="", stderr="")       # as journalctl 262 does
            out = out[:n] if opt["lines"][0] == "+" else list(reversed(out))[:n] if "--reverse" in argv else out[-n:]
        return types.SimpleNamespace(returncode=rc, stdout="\n".join(out), stderr="")
    run.asked = asked
    return run


@pytest.fixture
def readable(monkeypatch):
    monkeypatch.setattr(C, "can_read", lambda: True)


@pytest.mark.parametrize("line", [
    "[drm] " + AMD + "ring gfx timeout", "[drm:amdgpu_job_timedout] " + AMD + "ring gfx timeout", AMD + "ring vcn_0 timeout\nand a second line",
    "NVRM: Xid (0000:01:00): 109, pid=5000, name=a game.exe, channel 0x1", "NVRM: Xid (PCI:0000:01:00): 8, pid=<unknown>, name=<unknown>, channel 0x1"])
def test_other_forms_of_a_line(line):
    """Older kernels put `[drm]` in front, a line can have a second one, and a name can hold a blank."""
    (s,) = C.stops_in(rows([line]))
    assert s.words[0] and s.named == ([("a game.exe", 5000)] if "game" in line else [])


@pytest.mark.parametrize("line", ["[nvidia-drm] [GPU ID 0x00000100] Flip event timeout on head 0", "nvidia-modeset: ERROR: GPU:0: Error while waiting for GPU progress: 0x0000c67d:0 2:0:4048:4040",
                                  "nvidia-modeset: ERROR: GPU:0: Idling display engine timed out: 0x0000c67d:0:0:417"])
def test_nvidias_words_about_a_screen(line):
    (s,) = C.stops_in(rows([NV + "109, pid=5000, name=game.exe, channel 0x1", line]))
    assert s.screen and not s.fine


# --- the drivers' lines ------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,lines,want,names", CASES, ids=[c[0] for c in CASES])
def test_what_the_drivers_lines_mean(name, lines, want, names):
    (s,) = C.stops_in(rows(lines))
    assert (s.state, s.card, s.all, s.video, bool(s.screen)) == want and s.named == names
    assert C.begins(next(x for x in lines if C.meaning(x)))
    assert not any(re.match(r"(amdgpu|i915|xe) 0000:", w) for w in s.words)


@pytest.mark.parametrize("line", NOTHING)
def test_a_line_that_is_no_stop(line):
    assert C.stops_in(rows([line])) == [] and not C.begins(line)


def test_two_stops_two_cards_and_two_starts_of_the_pc_are_kept_apart():
    other = [x.replace("0000:03:00.0", "0000:0a:00.0") for x in DEAD]
    found = C.stops_in(sorted(rows(PART) + rows(other, T0 + 0.05) + rows(WHOLE, T0 + 200), key=lambda r: r.at))
    assert [(s.device, s.state, s.at) for s in found] == [("0000:03:00.0", "recovered", T0 + 0.30000000000000004), ("0000:0a:00.0", "failed", T0 + 0.05), ("0000:03:00.0", "recovered", T0 + 200)] or \
        [(s.device, s.state) for s in found] == [("0000:0a:00.0", "failed"), ("0000:03:00.0", "recovered"), ("0000:03:00.0", "recovered")]
    assert len(C.stops_in(rows(PART) + rows(PART, T0 + 50))) == 1 and len(C.stops_in(rows(PART) + rows(PART, T0 + 70))) == 2 and len(C.stops_in(rows(PART) + rows(PART, T0 + 30, OLD))) == 2


def test_a_second_try_counts_and_the_last_word_is_the_last_line():
    (s,) = C.stops_in(rows(PART) + rows([PART[3]], T0 + 20))
    assert s.state == "open"                                   # it came back once, and then stopped again
    (s,) = C.stops_in(rows(DEAD) + rows(WHOLE, T0 + 20))
    assert (s.state, s.words[1]) == ("recovered", "GPU reset(1) succeeded!")
    (s,) = C.stops_in(rows(WHOLE + [AMD + "[drm] *ERROR* flip_done timed out"]) + rows(PART, T0 + 9))
    assert s.fine                                              # the screen waited, and after the next restart it did not


def test_the_name_of_a_program_cannot_speak_for_tgos():
    evil = 'x". Infected \x1b['                               # the kernel keeps 15 characters of a name
    (s,) = C.stops_in(rows([PART[3], AMD + f" Process {evil} pid 5000 thread x pid 5"]))
    text = " ".join(C.seen(s))
    assert s.named[0][1] == 5000 and '"' not in s.named[0][0] and "\x1b" not in text and "Infected" in text
    (s,) = C.stops_in(rows([PART[3], AMD + " Process a pid 1 thread b pid 2 thread c pid 3"]))
    assert s.named == [("a", 1)]


def test_which_stop_touches_a_game():
    def one(lines):
        return C.stops_in(rows(lines))[0]
    assert C.touches(one(PART), {5000}) is True and C.touches(one(PART), set()) is None and C.touches(one(PART), {1}) is False
    assert C.touches(one(WHOLE), {1}) is True and C.touches(one(DEAD), set()) is True
    for name, hit in (("firefox-bin", False), ("RDD Process", False), ("chrome", False), ("Code Vein", False), ("Codevein.exe", None), ("kwin_wayland", None), ("Xwayland", None), ("ZenlessZoneZero", None)):
        assert C.touches(one([x.replace("BLUE PRINCE.exe", name) for x in PART]), set()) is hit, name
    video = next(c[1] for c in CASES if "#6158" in c[0])
    assert C.touches(one(video), {1}) is False and C.touches(one([video[0], video[2]]), {1}) is False      # a part for video, named or not


def test_a_program_that_is_none_of_the_games(pc, readable):
    """Steam lists every process of a game. So another 3D program's error is not blamed for a game that the player closed, and not told in the middle of one."""
    line = [NV + "31, pid=777, name={}, channel 0x1, intr 1. MMU Fault"]
    one = lambda name, lines=line: C.stops_in(rows([x.format(name) for x in lines]))[0]  # noqa: E731
    for name, hit in (("blender", False), ("ollama", False), ("kwin_wayland", None), ("Xwayland", None), ("gamescope-wl", None), ("plasmashell", None)):
        assert C.touches(one(name), {5000, 5001}) is hit, name
    assert C.touches(one("blender"), set()) is None                                               # Epic's launcher and a Flatpak name no numbers that can be compared
    assert C.touches(one("blender"), set(range(9000, 9000 + L.MAX_PIDS))) is None                              # the list was full
    assert C.touches(one("dxvk-submit", [I915 + "{}[777] context reset due to GPU hang"]), {5000}) is None      # i915 names a thread
    assert C.touches(one("blender", line + [NV + "31, pid=9, name=kwin_wayland, channel 0x1"]), {5000}) is None
    f, w, _ = why(pc, [line[0].format("blender")], T0 + 2950, code=0)
    assert (w.cause, w.notify, f.graphics, f.graphics_other.named) == ("normal", False, None, [("blender", 777)])


def test_a_restart_of_the_whole_chip_is_the_games_too(pc, monkeypatch, readable):
    """A chip inside a processor keeps its memory, so no line says that it's lost: also where a browser hung, the game may have lost its picture."""
    chip = [x.replace("WoWClassic.exe pid 5000", "firefox pid 9") for x in WHOLE if "VRAM" not in x]
    (s,) = C.stops_in(rows(chip))
    assert s.card and not s.all and C.touches(s, {5000}) is None
    (p,), _ = now_check(pc, monkeypatch, chip)
    assert "If the game is frozen" in p.summary
    pc.log.write_text("")
    assert why(pc, chip, T0 + 2990, code=1)[1].cause == "graphics"


@pytest.mark.parametrize("line,state,card", [
    (AMD + "GPU reset(2) failed with error -62", "failed", True), (AMD + "GPU reset end with ret = -62", "failed", True), (AMD + "GPU Recovery Failed: -62", "failed", True),
    (I915 + "Resetting rcs0 for preemption time out", "recovered", False), (I915 + "game.exe[5000] context reset due to GPU hang", "recovered", False),
    (I915 + "*ERROR* GT0: Failed to reset chip", "failed", True), (I915 + "*ERROR* GT0: Failed to initialise HW following reset (-5)", "failed", True),
    (I915 + "*ERROR* GT0: intel_gt_reset_global timed out, cancelling all in-flight rendering.", "failed", True), (I915 + "device wedged, needs recovery", "failed", True),
    (XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in game.exe [5000]", "recovered", False), (XE + "Tile0: GT0: Engine reset: engine_class=rcs, logical_mask: 0x1, guc_id=6", "recovered", False),
    (XE + "Tile0: GT0: Engine memory CAT error [18]: class=rcs, logical_mask: 0x1, guc_id=6", "recovered", False), (XE + "Tile0: GT0: Check job timeout: seqno=5, lrc_seqno=5, guc_id=6", "recovered", False),
    (XE + "Tile0: GT1: reset started", "open", True), (XE + "*ERROR* Tile0: GT0: reset failed (-ETIMEDOUT)", "failed", True), (XE + "device wedged, needs recovery", "failed", True),
    (XE + "*ERROR* CRITICAL: Xe has declared device 0000:03:00.0 as wedged.", "failed", True), (NV + "120, GSP task exception: 0x5 @ pc:0x1", "failed", True),
    *[(NV + f"{n}, pid=5000, name=Some Game.exe, channel 0x1", "recovered", False) for n in (8, 13, 31, 32, 69, 109)]])
def test_each_wording_counts_alone(line, state, card):
    """CASES holds several of a driver's lines at once, so one of them can speak for another whose wording was lost."""
    (s,) = C.stops_in(rows([line]))
    assert (s.state, s.card) == (state, card)


@pytest.mark.parametrize("name", ["firefox-bin", "waterfox-bin", "librewolf", "zen-bin", "chrome", "chromium-browse", "brave", "vivaldi-bin", "opera", "msedge", "RDD Process", "steamwebhelper", "Discord", "obs", "ffmpeg", "vlc",
                                  "mpv", "spectacle", "code"])
def test_a_program_that_is_no_game(name):
    lines = [x.replace("BLUE PRINCE.exe", name) for x in PART]
    assert C.touches(C.stops_in(rows(lines))[0], {1}) is False
    assert C.touches(C.stops_in(rows(lines + [AMD + " Process kwin_wayland pid 9 thread kwin_wayla:cs0 pid 10"]))[0], {1}) is None         # and another one that may have been the game's picture


@pytest.mark.parametrize("ring", ["vcn_unified_0", "vce0", "uvd", "jpeg_dec_0", "vpe"])
def test_each_part_for_video(ring):
    assert C.touches(C.stops_in(rows([AMD + f"ring {ring} timeout, signaled seq=3, emitted seq=5", AMD + f"Ring {ring} reset succeeded"]))[0], {1}) is False


def test_nvidias_driver_says_only_that_it_ended_a_programs_work(pc, monkeypatch, readable):
    """Nothing in its lines says "restarted", and after an error (numbers 13, 31, 32 and 69) the card had not even stopped."""
    ended = "and the driver ended the work of the program that had failed"
    for n, did in ((109, "stopped responding"), (8, "stopped responding"), (13, "reported an error"), (31, "reported an error"), (32, "reported an error"), (69, "reported an error")):
        (p,), _ = now_check(pc, monkeypatch, [NV + f"{n}, pid=5000, name=game.exe, channel 0x1"])
        assert p.title == f"The graphics card {did}" and f', while "Game X" was running, {ended}' in p.summary and f"The graphics card {did} at " in P.as_text(p) and "restarted" not in P.as_text(p)
    pc.log.write_text("")
    f, w, text = why(pc, [NV + "31, pid=5000, name=game.exe, channel 0x1"], T0 + 2990, code=1)
    assert w.title.endswith(": the graphics card reported an error") and "stopped responding" not in w.summary
    (s,) = C.stops_in(rows([NV + "31, pid=5000, name=game.exe, channel 0x1", NV + "109, pid=5000, name=game.exe, channel 0x1"]))
    assert C.did(s) == "stopped responding"
    (s,) = C.stops_in(rows([NV + "31, pid=5000, name=game.exe, channel 0x1", "nvidia-modeset: ERROR: GPU:0: Idling display engine timed out: 0x1"]))
    assert not s.fine and C.did(s) == "stopped responding"


def test_whose_picture_is_lost():
    def one(lines):
        return C.effect(C.stops_in(rows(lines))[0])
    assert one(PART).startswith("The program whose work was stopped loses its picture then, and most")
    assert one([x for x in WHOLE if "VRAM" not in x]).startswith("The program whose work was stopped loses its picture then, other programs can too, and most")
    assert one(WHOLE).startswith("Every open program loses") and one(DEAD).startswith("Every open program can lose")


# --- reading the journal -----------------------------------------------------------------------------------------------------------------------------------

def test_the_journal_is_read_within_limits(readable):
    run = kernel(rows(PART))
    (s,) = C.stops(T0 - 5, T0 + 5, run)
    (argv,) = run.asked
    assert s.named and argv[0] == "journalctl" and "_TRANSPORT=kernel" in argv and f"--lines={C.LINES}" in argv and f"--since=@{T0 - 5}" in argv and "--reverse" in argv
    assert not any(a.startswith("PRIORITY") for a in argv)
    run = kernel(rows([AMD + "Dumping IP State"] * 3 * C.LINES, T0 - 700) + rows(PART))
    assert len(C.stops(T0 - 900, T0 + 5, run)) == 1            # of too many lines the newest are kept
    C.kernel_rows(T0, T0 + 1, run, notable=True)
    assert {f"PRIORITY={n}" for n in range(6)} <= set(run.asked[-1]) and "PRIORITY=6" not in run.asked[-1]


def test_thousands_of_other_lines_do_not_hide_a_stop(readable):
    """A card that hangs can come with a flood about its slot. So journalctl is asked for the drivers' lines alone."""
    flood = [C.Row(T0 + 2 + i / 100, "pcieport 0000:00:01.1: AER: Correctable error message received", BOOT) for i in range(3 * C.LINES)]
    assert [s.state for s in C.stops(T0 - 5, T0 + 90, kernel(rows(DEAD), flood))] == ["failed"]
    assert all(re.search(C.PICK, x) for x in (*sum((c[1] for c in CASES), []), "Out of memory: Killed process 5 (x)") if x != "[drm] nothing")


def test_no_line_and_no_answer_are_told_apart(readable):
    """`journalctl --grep` ends with 1 for both."""
    assert C.stops(T0 - 5, T0 + 90, kernel(rows(["usb 1-2: x"]))) == [] and C.stops(T0 - 5, T0 + 90, kernel()) == []
    assert C.stops(T0 - 5, T0 + 90, kernel(rows(DEAD), rc=1)) is None                                         # it stopped in the middle
    assert C.stops(T0 - 5, T0 + 90, lambda argv, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="")) is None


def test_the_line_about_the_screen_is_shown():
    (s,) = C.stops_in(rows(BLACK))
    assert C.seen(s)[1:3] == ['Its last line about it: "GPU reset(1) succeeded!".', 'After that, about the screen: "[drm] *ERROR* [CRTC:77:crtc-0] flip_done timed out".']


def test_work_that_ended_after_all():
    """The driver says then that it leaves out the restart, and its last line is the same as after one."""
    (s,) = C.stops_in(rows([*WHOLE[:6], AMD + "Guilty job already signaled, skipping HW reset", AMD + "GPU reset(1) succeeded!"]))
    assert s.fine and C.how(s) == "it went on by itself before the driver had restarted it" and "restarted" not in C.effect(s)
    (s,) = C.stops_in(rows([*WHOLE[:6], AMD + "Guilty job already signaled, skipping HW reset", AMD + "GPU reset(1) succeeded!", *WHOLE]))
    assert C.how(s) == "the driver restarted it"


def test_an_error_is_not_called_a_stop(pc, monkeypatch, readable):
    lines = [NV + "31, pid=5000, name=game.exe, channel 0x1, intr 1. MMU Fault"]
    (p,), _ = now_check(pc, monkeypatch, lines)
    text = P.as_text(p) + why(Pc(pc.home / "b"), lines, T0 + 2990, code=1)[2]
    assert text.count("the graphics card reported an error") >= 1 and "The graphics card reported an error" in text and "stop of the graphics card" not in text and "stopped responding" not in text


def test_what_cannot_be_read_is_not_called_nothing(readable, monkeypatch):
    def gone(argv, **k):
        raise FileNotFoundError("journalctl")
    assert C.stops(T0, T0 + 1, kernel(rows(PART), rc=1)) is None and C.stops(T0, T0 + 1, gone) is None and C.stops(T0, T0 + 1, kernel()) == []
    monkeypatch.setattr(C, "can_read", lambda: False)
    assert C.stops(T0, T0 + 1, kernel(rows(PART))) is None


@pytest.mark.parametrize("line", ["", "{", "[]", "[" * 100000, "null", '{"MESSAGE": "x"}', '{"MESSAGE": [97, 256], "__REALTIME_TIMESTAMP": "1"}', '{"MESSAGE": [97, true], "__REALTIME_TIMESTAMP": "1"}', '{"MESSAGE": ["a"], "__REALTIME_TIMESTAMP": "1"}', '{"MESSAGE": "x", "__REALTIME_TIMESTAMP": 5}',
                                  '{"MESSAGE": "x", "__REALTIME_TIMESTAMP": "' + "9" * 30 + '"}', b"\xff\xfe"])
def test_a_line_of_journalctl_that_is_none(line):
    assert C.row(line) is None


@pytest.mark.parametrize("line", [NV + "109, pid=5000, name={}, channel 0x1", XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in {} [5000]", I915 + "{}[5000] context reset due to GPU hang"])
def test_a_name_that_the_kernel_cut_in_the_middle_of_a_letter(line):
    before, after = line.encode().split(b"{}")
    raw = before + "\u041a\u043e\u0441\u043c\u0438\u0447\u0435\u0441\u043a\u0430\u044f.exe".encode()[:15] + after          # 15 bytes, and each letter has two
    r = C.row(json.dumps({"MESSAGE": list(raw), "__REALTIME_TIMESTAMP": str(T0 * 10**6)}))
    assert C.begins(r.text) and C.stops_in([r])[0].named[0][1] == 5000


def test_who_may_read_the_journal(tmp_path):
    (tmp_path / "id").write_text("ab" * 16 + "\n")
    there = tmp_path / "journal" / ("ab" * 16)
    assert not C.can_read((tmp_path / "journal",), tmp_path / "id") and not C.can_read((tmp_path / "journal",), tmp_path / "none")
    there.mkdir(parents=True)
    (there / "system.journal").write_text("")
    assert C.can_read((tmp_path / "none", tmp_path / "journal"), tmp_path / "id")


def follower(tmp_path, body):
    """NewLines with a program of the test in place of journalctl."""
    script = tmp_path / "journalctl.py"
    script.write_text(body)
    started = []

    def popen(argv, **k):
        started.append(argv)
        return subprocess.Popen([sys.executable, str(script)], **k)
    return C.NewLines(popen, lambda: True), started


def until(what, limit=10.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if got := what():
            return got
        time.sleep(0.02)
    raise AssertionError("nothing came")


def test_new_lines_come_without_waiting_for_them(tmp_path):
    line = json.dumps({"MESSAGE": PART[3], "__REALTIME_TIMESTAMP": str(T0 * 10**6)})
    log, started = follower(tmp_path, f"import sys, time\nsys.stdout.write({line!r}[:40]); sys.stdout.flush(); time.sleep(0.3)\nprint({line!r}[40:], flush=True)\ntime.sleep(60)\n")
    began = time.monotonic()
    assert log.rows() == [] and time.monotonic() - began < 0.25                                   # it does not block
    assert [r.text for r in until(log.rows)] == [PART[3]]                                          # a line that came in two pieces is one line
    p = log.p
    log.close()
    assert p.poll() is not None and log.p is None and len(started) == 1 and "--follow" in started[0] and "--lines=0" in started[0]


def test_a_flood_of_lines_is_read_at_once_and_not_a_pipe_at_a_time(tmp_path):
    line = json.dumps({"MESSAGE": "x" * 300, "__REALTIME_TIMESTAMP": str(T0 * 10**6)})
    log, _ = follower(tmp_path, f"import time\nfor _ in range(600): print({line!r})\nprint(flush=True)\ntime.sleep(60)\n")       # 200 KB; a pipe holds 64
    got = log.rows()                                           # starts it
    time.sleep(1)
    got += log.rows()
    assert len(got) > 500
    log.close()


def test_a_follower_that_ends_is_not_started_for_ever(tmp_path):
    log, started = follower(tmp_path, "")
    for _ in range(400):
        log.rows()
        time.sleep(0.005 if len(started) < 3 else 0)
    assert len(started) <= 3 and log.p is None
    log, started = C.NewLines(lambda *a, **k: (_ for _ in ()).throw(OSError("no such program")), lambda: True), []
    assert log.rows() == [] and log.rows() == [] and log.left == 0
    assert C.NewLines(None, lambda: False).rows() == []                                            # who may not read the journal starts nothing


# --- why a game closed -------------------------------------------------------------------------------------------------------------------------------------

def why(pc, lines, at, start=T0, lasted=3000, run=None, **k):
    if not (pc.root / "steamapps/common/Game X").exists():
        pc.game("5", "Game X")
    pc.ran("5", start, lasted, **k)
    s = W.sessions(pc.home)[-1]
    f = W.gather(s, pc.home, ENTRIES, W.Checks(list(ALL)), run or kernel(rows(lines, at)))
    w = W.explain(f)
    return f, w, P.as_text(W.report(f, w)) if w.title else W.in_a_line(f, w)


def test_a_game_that_closes_after_the_card_stopped(pc, readable):
    f, w, text = why(pc, PART, T0 + 2990, code=0)
    assert (w.cause, w.source, w.save, w.notify) == ("graphics", "recorded", True, True) and w.title == '"Game X" closed after 50 minutes: the graphics card stopped responding'
    assert '"BLUE PRINCE.exe". That was the game.' in text and w.summary.startswith("10 seconds before that, the card stopped responding") and "ring gfx_0.0.0 timeout" in text
    assert C.RESTART not in text and STAYS_BLACK not in text
    assert "Alt" not in w.summary and len(w.summary) <= P.MAX_SUMMARY


@pytest.mark.parametrize("lines,before,k,cause", [
    (WHOLE, 170, dict(code=0), "graphics"), (WHOLE, 190, dict(code=0), "normal"), (DEAD, 100, dict(code=137), "graphics"),       # Steam's Stop button after a picture that stood still
    ([x for x in PART if "Process" not in x], 50, dict(code=0), "graphics"), ([x for x in PART if "Process" not in x], 100, dict(code=0), "normal"),
    ([x for x in PART if "Process" not in x], 100, dict(code=1), "graphics"), ([x.replace("BLUE PRINCE.exe pid 5000", "firefox pid 9") for x in PART], 10, dict(code=1), "error"),
    ([x.replace("BLUE PRINCE.exe pid 5000", "kwin_wayland pid 9") for x in PART], 10, dict(code=1), "graphics"), (PART, 170, dict(code=0), "graphics"),
    (PART, 10, dict(code=0, lasted=20), "graphics"), ([], 0, dict(code=0), "normal")])
def test_when_a_stop_is_the_reason(pc, readable, lines, before, k, cause):
    lasted = k.pop("lasted", 3000)
    f, w, text = why(pc, lines, T0 + lasted - before, lasted=lasted, **k)
    assert w.cause == cause, text
    if cause != "graphics" and lines and before < 180:
        assert "the graphics card stopped responding, and the driver restarted" in text       # it is not hidden: TGOS says that it sees no sign


def test_a_stop_after_the_end_or_before_the_start_is_not_the_reason(pc, readable):
    assert why(pc, WHOLE, T0 + 3005)[1].cause == "normal"
    assert why(Pc(pc.home / "b"), WHOLE, T0 - 10, lasted=30)[1].cause == "unknown"


def test_the_words_of_an_anti_cheat_come_first_and_a_crash_does_not(pc, readable):
    f = W.Facts(L.Session("steam", "5", T0, T0 + 20, 0), "Game X", OPEN, signal=11, graphics=hung(5000, at=T0 + 10), graphics_read=True)
    assert W.explain(f).cause == "graphics" and "signal 11" in P.as_text(W.report(f, W.explain(f)))
    f.said = [L.Said("Easy Anti-Cheat", False, "No anti-cheat module has been found for this game and platform.", 204)]
    assert W.explain(f).cause == "refused"


@pytest.mark.parametrize("crashed,k,hit", [(False, dict(exit_code=0), False), (False, dict(exit_code=None), False), (True, dict(exit_code=0), True), (False, dict(exit_code=None, signal=11), True),
                                           (False, dict(exit_code=0, start=T0 + 2800), True)])
def test_a_stop_that_names_nobody_a_minute_and_a_half_before_the_end(readable, crashed, k, hit):
    """Whoever plays on for that long still had a picture, unless the game crashed, had a signal, or closed in its first minutes."""
    s = L.Session("epic", "5", k.pop("start", T0), T0 + 3000, **k)
    g, other, read = W.stopped_card(s, s.end, crashed, kernel(rows([x for x in PART if "Process" not in x], T0 + 2900)))
    assert read and (g is not None, other is None) == (hit, hit)
    s.clock_moved = True                                       # the log's times and the kernel's do not belong together
    assert W.stopped_card(s, s.end, crashed, kernel(rows(PART, T0 + 2900))) == (None, None, False)


def test_a_stop_in_the_second_of_the_end_counts(readable):
    s = L.Session("steam", "5", T0, T0 + 3000, 1, pids={5000})
    assert W.stopped_card(s, s.end, False, kernel(rows(PART[3:], T0 + 3000.4)))[0].named and W.stopped_card(s, s.end, False, kernel(rows(PART, T0 + 3001)))[0] is None


def test_what_comes_before_the_card_and_what_does_not():
    f = W.Facts(L.Session("epic", "5", T0, T0 + 3000), "Fortnite", OPEN, shut=T0 + 2990.0, graphics=hung(5000, at=T0 + 2980), graphics_read=True)
    w = W.explain(f)
    assert w.cause != "graphics" and "the graphics card stopped responding" in W.in_a_line(f, w)                       # its own log says that it closed in order
    f = W.Facts(L.Session("steam", "5", T0, T0 + 20, 1), "Game X", OPEN, missing_runtime="Proton EasyAntiCheat Runtime", graphics=hung(5000, at=T0 + 10), graphics_read=True)
    assert W.explain(f).cause == "graphics"


def test_a_report_with_another_reason_still_names_the_stop():
    f = W.Facts(L.Session("steam", "5", T0, T0 + 20, 0), "Game X", OPEN, graphics=hung(5000, at=T0 + 10), graphics_read=True,
                said=[L.Said("Easy Anti-Cheat", False, "No anti-cheat module has been found for this game and platform.", 204)])
    w = W.explain(f)
    text = P.as_text(W.report(f, w))
    assert w.cause == "refused" and "the graphics card stopped responding, and the driver restarted" in text and "no sign that this ended the game" not in text


def test_a_stop_long_before_the_end_is_not_denied(pc, readable):
    f, w, text = why(pc, PART, T0 + 100, code=1)
    assert w.cause == "error" and "graphics" not in text
    C.note(pc.home, C.stops_in(rows(PART, T0 + 100))[0], "game")
    C.note(pc.home, C.stops_in(rows(PART, T0 - 5000))[0], "game")                       # in another game
    pc.log.write_text("")
    assert f"At {time.strftime('%H:%M:%S', time.localtime(T0 + 100))} the graphics card had a problem while the game ran, and a notice said so then." in why(pc, PART, T0 + 100, code=1)[2]


@pytest.mark.parametrize("gone", [1, 2, 3, 5])
def test_a_game_that_is_gone_before_the_card_is_back(pc, readable, gone):
    """The driver ends all waiting work first, and restarts the whole card after that: 7 seconds are usual."""
    pc.game("5", "Game X")
    pc.ran("5", T0, 1000, code=1)
    f = W.gather(W.sessions(pc.home)[-1], pc.home, ENTRIES, W.Checks(list(ALL)), kernel(rows(WHOLE, T0 + 1000 - gone, step=0.7)))
    assert f.graphics.fine and "the driver restarted it" in W.explain(f).summary


def test_a_check_waits_for_a_card_that_is_being_restarted(pc, monkeypatch, readable):
    pc.game("5", "Game X")
    pc.ran("5", T0, 1000, code=1)
    now, shown = [T0 + 1006.0], []
    monkeypatch.setattr(W.time, "time", lambda: now[0])
    lines = rows(WHOLE, T0 + 999, step=1)

    def run(argv, **k):
        return kernel([r for r in lines if r.at <= now[0]])(argv, **k)
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda p, sent: shown.append(p), run, lambda s: now.__setitem__(0, now[0] + s)) == 0
    assert now[0] == T0 + 1006 + C.SETTLE and "the driver restarted it" in shown[0].summary and C.RESTART not in P.as_text(shown[0])
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda p, sent: shown.append(p), kernel(rows(WHOLE[:6], T0 + 800)), lambda s: pytest.fail("it waited for a stop of long ago")) == 0


def test_a_game_that_is_started_again_while_the_check_waits(pc, monkeypatch, readable):
    pc.game("5", "Game X")
    pc.ran("5", T0, 1000, code=1)
    monkeypatch.setattr(W.time, "time", lambda: T0 + 1006.0)

    def play(_seconds):
        with pc.log.open("a") as f:
            f.write(f'[{stamp(T0 + 1008)}] AppID 5 adding PID 6000 as a tracked process "x waitforexitandrun /x/game.exe"\n')
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda *a: pytest.fail("told"), kernel(rows(WHOLE[:6], T0 + 999)), play) == 0
    tries = []
    pc.log.write_text("")
    pc.ran("5", T0, 1000, code=1)
    monkeypatch.setattr(notice, "show", lambda n, **k: tries.append(n))
    monkeypatch.setattr(W.time, "sleep", play)
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, run=kernel(rows(PART, T0 + 999))) == 0 and len(tries) == 1


@pytest.mark.parametrize("before,cause,told", [(179, "graphics", True), (181, "graphics", True), (190, "error", False)])
def test_a_stop_at_the_edge_of_the_three_minutes_is_not_cut_in_two(pc, readable, before, cause, told):
    lines = rows([WHOLE[0], WHOLE[5], WHOLE[10]], T0 + 2999 - before, step=2.5)
    C.note(pc.home, C.stops_in(lines)[0], "game")
    f, w, _ = why(pc, [], T0, run=kernel(lines), lasted=2999, code=1)
    assert (w.cause, f.graphics_told) == (cause, told)


def test_a_game_that_the_kernel_ended_because_the_memory_was_full(pc, readable):
    desktop = [x.replace("BLUE PRINCE.exe pid 5000", "kwin_wayland pid 9") for x in PART]
    killed = lambda pid, what="Out of memory": rows([f"{what}: Killed process {pid} (game.exe) total-vm:1kB"], T0 + 2999)  # noqa: E731
    causes = {}
    for i, other in enumerate(([], killed(5000), killed(5000, "Memory cgroup out of memory"), killed(50001))):
        causes[i] = why(Pc(pc.home / str(i)), [], T0, run=kernel(rows(desktop, T0 + 2840), other), code=137)[1].cause
    assert causes == {0: "graphics", 1: "memory", 2: "stopped", 3: "graphics"}


def test_what_keeps_a_game_out_all_the_same_is_said_too():
    """The card stopped in the first seconds of a game that never opens on this PC."""
    stop = hung(5000, at=T0 + 10)
    cod = [e for e in W.game_entries(str(REPO / "data/games/games.yaml")) if e["title"] == "Call of Duty: Black Ops 7"]
    f = W.Facts(L.Session("steam", "5", T0, T0 + 14, 1), "Call of Duty", cod, graphics=stop, graphics_read=True)
    w = W.explain(f)
    assert w.cause == "graphics" and "The game doesn't support Linux anyway." in w.summary and w.todo[0] == W.ONLY_WINDOWS and "Start the game again" not in " ".join(w.todo) and len(w.summary) <= P.MAX_SUMMARY
    f = W.Facts(L.Session("steam", "5", T0, T0 + 20, 1), "Game X", OPEN, missing_runtime="Proton EasyAntiCheat Runtime", graphics=stop, graphics_read=True)
    w = W.explain(f)
    assert w.cause == "graphics" and "Proton EasyAntiCheat Runtime" in w.summary and "Proton EasyAntiCheat Runtime" in w.todo[0]
    fortnite = [e for e in W.game_entries(str(REPO / "data/games/games.yaml")) if e["title"] == "Fortnite"]
    failed = W.Checks([i for i in ALL if i != "TPM-1"], ["TPM-1"], fixes={"TPM-1": "Switch the TPM on."})
    for tool in ("", "Proton EasyAntiCheat Runtime"):
        f = W.Facts(L.Session("epic", "Fortnite", T0, T0 + 20, 1), "Fortnite", fortnite, checks=failed, graphics=stop, graphics_read=True, missing_runtime=tool)
        w = W.explain(f)
        assert w.cause == "graphics" and "the security chip (TPM) isn't on" in w.summary and any("Switch the TPM on" in x for x in w.todo) and len(w.summary) <= P.MAX_SUMMARY
        assert "Start it again" in w.summary and (not tool or tool in w.summary and tool in w.todo[0])
    f = W.Facts(L.Session("steam", "5", T0, T0 + 4, 127), "Game X", OPEN, graphics=stop, graphics_read=True)
    w = W.explain(f)
    assert w.cause == "error" and w.title == "Game X couldn't start" and "the graphics card stopped responding" in P.as_text(W.report(f, w))


def test_the_numbers_of_a_flatpaks_processes_are_its_own(readable):
    """Steam's log in a Flatpak holds numbers of another count: 5000 there is not the kernel's 5000."""
    s = L.Session("steam", "5", T0, T0 + 3000, 0, flatpak=True, pids={5000})
    assert W.stopped_card(s, s.end, False, kernel(rows([x.replace("BLUE PRINCE.exe", "firefox") for x in PART], T0 + 2995)))[0] is None
    f = W.Facts(s, "Game X", OPEN, graphics=hung(5000, at=T0 + 2995), graphics_read=True)
    assert "That was the game." not in P.as_text(W.report(f, W.explain(f)))


def test_a_crash_that_systemd_recorded_counts_for_the_card(pc, monkeypatch, readable):
    monkeypatch.setattr(L, "crash_of", lambda s, run: L.Crash(signal=6))
    assert why(pc, [x for x in PART if "Process" not in x], T0 + 2900, code=0)[1].cause == "graphics"


def test_a_log_that_was_cut_off_is_still_read(readable):
    """run_bounded gives no return code when it stopped at its limit of bytes."""
    (s,) = C.stops(T0 - 5, T0 + 5, kernel(rows(PART), rc=None))
    assert s.fine


def test_what_tgos_could_not_look_into_is_said(pc, monkeypatch, readable):
    f, w, text = why(pc, [], T0, lasted=20)
    assert "graphics" not in text                              # nothing found is not worth a line
    monkeypatch.setattr(C, "can_read", lambda: False)
    assert "This account can't read the system's log" in why(Pc(pc.home / "b"), [], T0, lasted=20)[2]


def test_a_game_in_epics_launcher(pc, readable):
    (pc.epic / "logs").mkdir(parents=True)
    (pc.epic / "logs/EpicGamesLauncher_2026-12-16_05-00-00.log").write_text("\n".join(epic_lines(T0, 3000)) + "\n")
    s = W.sessions(pc.home)[-1]
    f = W.gather(s, pc.home, ENTRIES, W.Checks(list(ALL)), kernel(rows(PART, T0 + 2995)))
    assert W.explain(f).cause == "graphics" and "TGOS can't" not in W.explain(f).summary


# --- while a game runs -------------------------------------------------------------------------------------------------------------------------------------

class Lines:
    def __init__(self):
        self.next, self.closed = [], 0

    def rows(self):
        out, self.next = self.next, []
        return out

    def close(self):
        self.closed += 1


@pytest.fixture
def clock(monkeypatch):
    now = types.SimpleNamespace(t=100.0)
    monkeypatch.setattr(W.time, "monotonic", lambda: now.t)
    return now


def game(start=T0, app="5"):
    return L.Session("steam", app, start, pids={5000})


def test_the_card_is_handed_over_once_while_the_game_runs(clock):
    told, log = [], Lines()
    c = W.Card(told.append, log)
    log.next = rows(PART)
    c.look(game())
    clock.t += C.SETTLE - 1
    c.look(game())
    assert told == []
    clock.t += 1
    c.look(game())
    assert told == [f"graphics-now-{T0}-steam-5-{T0}"] and C.INSTANCE.fullmatch(told[0])
    log.next = rows(PART, T0 + 60)
    c.look(game())
    clock.t += 60
    c.look(game())
    assert len(told) == 1                                      # once for each start of a game
    log.next = rows(PART, T0 + 900)
    c.look(game(T0 + 800))
    clock.t += 60
    c.look(game(T0 + 800))
    assert len(told) == 2


def test_a_game_that_has_ended_by_then_is_told_as_that(clock):
    told, log = [], Lines()
    c = W.Card(told.append, log)
    log.next = rows(WHOLE)
    c.look(game())
    clock.t += 3
    c.look(None)
    clock.t += 60
    c.look(game(T0 + 70))
    clock.t += 60
    c.look(game(T0 + 70))
    assert told == [] and log.closed == 1                      # and without a game nothing listens
    log.next = rows(NOTHING)
    c.look(game(T0 + 70))
    clock.t += 60
    c.look(game(T0 + 70))
    assert told == []


def test_a_browsers_stop_does_not_use_up_the_notice(clock):
    told, log = [], Lines()
    c = W.Card(told.append, log)
    for lines, want in (([x.replace("BLUE PRINCE.exe pid 5000", "firefox pid 9") for x in PART], 0), (PART, 1), (PART, 1)):
        log.next = rows(lines, T0 + clock.t)
        c.look(game())
        clock.t += 60
        c.look(game())
        assert len(told) == want


def looked(monkeypatch, *stops, turns=30):
    """What Card hands over when these lines come, each group at its own second, while one game runs and the watcher looks every STEP seconds."""
    told, log, now = [], Lines(), types.SimpleNamespace(t=0.0)
    monkeypatch.setattr(W.time, "monotonic", lambda: now.t)
    c, lines = W.Card(lambda name: told.append((now.t, name)), log), sorted((r for at, x in stops for r in rows(x, T0 + at, step=min(0.1, 1 / len(x)))), key=lambda r: r.at)
    while now.t < (lines[-1].at - T0) + turns * W.STEP:
        log.next = [r for r in lines if now.t - W.STEP < r.at - T0 <= now.t]
        c.look(game())
        now.t += W.STEP
    return told


def test_one_line_after_another_does_not_put_the_message_off(monkeypatch):
    ((when, _),) = looked(monkeypatch, *((3 * i, PART[3:4]) for i in range(60)))                 # a card that stops again every few seconds, and no word that it came back
    assert C.LAST_WORD <= when <= C.LAST_WORD + W.STEP


@pytest.mark.parametrize("back", [2, 14.3, 57.8])
def test_the_message_waits_for_the_drivers_last_word(monkeypatch, back):
    """14.3 and 57.8 seconds are two of the restarts of a whole card that people reported (evidence/fixes/graphics-hangs/README.md). A flood of other lines does not hide the last word."""
    ((when, _),) = looked(monkeypatch, (0, WHOLE[:6]), (0.7, ["pcieport 0000:00:01.1: AER: Correctable error message received"] * C.LINES), (back, WHOLE[10:11]))
    assert max(back, C.SETTLE) <= when <= max(back, C.SETTLE) + 2 * W.STEP


@pytest.mark.parametrize("stops,want", [((PART, DEAD), [0, 1]), (([NV + "31, pid=5000, name=game.exe, channel 0x1"], [NV + "79, GPU has fallen off the bus."]), [0, 1]), ((PART, WHOLE), [0]),
                                        ((DEAD, PART, DEAD), [0]), ((PART, WHOLE, DEAD, DEAD), [0, 2])])
def test_a_card_that_is_lost_is_told_also_after_a_small_stop(monkeypatch, stops, want):
    """One an hour. The first one is told, and after that the one that matters: only then does the PC need a restart."""
    told = looked(monkeypatch, *((3600 * i, x) for i, x in enumerate(stops)))
    assert [int(C.INSTANCE.fullmatch(name)[2]) for _, name in told] == [T0 + 3600 * i for i in want]


@pytest.mark.parametrize("second", [20, 200])
def test_a_card_that_stays_dead_is_told_once(monkeypatch, second):
    """NVIDIA's driver writes the same line again and again then."""
    assert len(looked(monkeypatch, *((second * i, WAITS) for i in range(20)))) == 1


@pytest.mark.parametrize("launcher", ["steam", "epic"])
def test_the_watcher_listens_while_a_game_runs(pc, monkeypatch, tmp_path, clock, launcher):
    """The whole way from the launcher's log to the unit that shows the message: without it nobody is told anything during a game."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr("tgos.dashboard.sources.local_boot_id", lambda: "b")
    monkeypatch.setattr(W.time, "time", lambda: T0)
    asked, log, turns = [], Lines(), []

    def sleep(_):
        if not turns:                                          # after the first look the game begins, and the card stops
            if launcher == "steam":
                pc.log.write_text(f'[{stamp(T0 + 10)}] AppID 5 adding PID 5000 as a tracked process "x waitforexitandrun /x/game.exe"\n')
            else:
                (pc.epic / "logs").mkdir(parents=True)
                (pc.epic / "logs/EpicGamesLauncher_2026-12-16_05-00-00.log").write_text("\n".join(epic_lines(T0 + 10, 3000)[:-1]) + "\n")
            log.next = rows(PART, T0 + 30)
        turns.append(1)
        clock.t += W.STEP
    W.watch(pc.home, ended=asked.append, sleep=sleep, turns=8, log=log)
    assert asked[0] == f"graphics-login-{T0}" and [bool(C.INSTANCE.fullmatch(x)) and x.startswith(f"graphics-now-{T0 + 30}-{launcher}-") for x in asked[1:]] == [True]


def test_the_live_follower_asks_for_what_it_can_read_and_for_the_kernel_alone():
    assert {"--output=json", "_TRANSPORT=kernel", "--follow", "--lines=0", "--output-fields=MESSAGE"} <= set(C.NewLines.ARGV)


@pytest.mark.parametrize("old", [T0 - 900, T0 + 3500])
def test_a_clock_that_was_ahead_at_the_login_does_not_stop_the_listening(pc, monkeypatch, old):
    """Windows leaves the PC's clock on local time: until the network has set it right, Linux can be an hour ahead."""
    monkeypatch.setattr(W.time, "time", lambda: T0 + 3600)
    pc.log.write_text(f'[{stamp(old)}] AppID 4 adding PID 10 as a tracked process "x waitforexitandrun /x/4.exe"\n'
                      f"[{stamp(old + 5)}] AppID 4 no longer tracking PID 10, exit code 0\n[{stamp(old + 5)}] Remove 4 from running list\n")
    w = W.Watcher(pc.home, lambda s: None)
    w.look()
    assert w.runs() is None
    monkeypatch.setattr(W.time, "time", lambda: T0 + 60)
    with pc.log.open("a") as f:
        f.write(f'[{stamp(T0 + 60)}] AppID 5 adding PID 20 as a tracked process "x waitforexitandrun /x/5.exe"\n')
    w.look()
    assert w.runs().app == "5"


def test_which_game_runs(pc, monkeypatch):
    monkeypatch.setattr(W.time, "time", lambda: T0)
    w = W.Watcher(pc.home, lambda s: None)

    def add(*lines):
        with pc.log.open("a") as f:
            f.write("\n".join(lines) + "\n")
        w.look()
        return w.runs()
    begin = lambda app, at, pid: f'[{stamp(at)}] AppID {app} adding PID {pid} as a tracked process "x waitforexitandrun /x/{app}.exe"'  # noqa: E731
    assert add(begin(1, T0 - 900, 10)) is None                 # started before this login: Steam died with the desktop, and its log has no end for it
    assert add(begin(5, T0 + 10, 20)).app == "5"
    assert add(begin(6, T0 + 20, 30)).app == "6"
    assert add(f"[{stamp(T0 + 30)}] AppID 6 no longer tracking PID 30, exit code 0", f"[{stamp(T0 + 30)}] Remove 6 from running list") is None      # the other one began before one that has ended


def now_check(pc, monkeypatch, lines, at=T0 + 100, ended=False, notices=True):
    now = [at + 15.0]
    monkeypatch.setattr(W.time, "time", lambda: now[0])
    monkeypatch.setattr(W.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    if not (pc.root / "steamapps/common/Game X").exists():
        pc.game("5", "Game X")
    for old in P.user_dir(pc.home).glob("*"):
        old.unlink()
    pc.ran("5", T0, 104) if ended else pc.log.write_text(f'[{stamp(T0)}] AppID 5 adding PID 5000 as a tracked process "x waitforexitandrun /x/game.exe"\n')
    W.set_notices(pc.home, notices)
    shown = []
    assert W.check(f"graphics-now-{at}-steam-5-{T0}", pc.home, ENTRIES, lambda p, sent: (shown.append(p), sent()), kernel(rows(lines, at))) == 0
    return shown, P.read_all(pc.home)[0]


def test_the_notice_in_the_game_and_none_at_its_end(pc, monkeypatch, readable):
    shown, saved = now_check(pc, monkeypatch, PART)
    assert [p.title for p in shown] == ["The graphics card stopped responding"] and 'while "Game X" was running' in shown[0].summary and "close it with Alt+F4" in shown[0].summary
    assert [p.kind for p in saved] == ["graphics"]
    pc.log.write_text("")
    pc.ran("5", T0, 130, code=137)                             # the player closed it, 30 seconds later
    told = []
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, told.append, kernel(rows(PART, T0 + 100))) == 0
    assert told == [] and "the graphics card stopped responding" in P.read_all(pc.home)[0][0].title           # a report, no second notice


def test_a_card_that_does_not_come_back_asks_for_a_restart(pc, monkeypatch, readable):
    (p,), _ = now_check(pc, monkeypatch, DEAD)
    assert "restart the PC" in p.summary and "Alt+F4" not in P.as_text(p) and C.KEYS in P.as_text(p)


def test_no_notice_in_the_game(pc, monkeypatch, readable):
    assert now_check(pc, monkeypatch, PART, ended=True) == ([], [])
    assert now_check(pc, monkeypatch, [x.replace("BLUE PRINCE.exe pid 5000", "firefox pid 9") for x in PART]) == ([], [])
    shown, saved = now_check(pc, monkeypatch, PART, notices=False)
    assert shown == [] and len(saved) == 1 and C.told(pc.home) == []


BLACK = WHOLE + [AMD + "[drm] *ERROR* [CRTC:77:crtc-0] flip_done timed out"]
WAITS = [NV + "119, pid=5000, name=game.exe, Timeout after 6s of waiting for RPC response from GPU0 GSP!"]


@pytest.mark.parametrize("lines,says", [(BLACK, "the driver restarted it, but the screen didn't respond after that"), (WAITS, "there's no sign that it came back"), (DEAD, "the driver couldn't restart it"),
                                        ([NV + "79, GPU has fallen off the bus."], "only a restart of the PC brings it back"), ([XE + "*ERROR* CRITICAL: Xe has declared device 0000:03:00.0 as wedged."], "only a restart of the PC brings it back")])
def test_a_card_that_is_not_fine_asks_for_a_restart_and_is_told_again(pc, monkeypatch, readable, lines, says):
    """The most common black screen: the driver says that the restart succeeded, and the picture never comes (#6160)."""
    (p,), _ = now_check(pc, monkeypatch, lines)
    text = P.as_text(p)
    assert says in p.summary and C.RESTART in text and p.summary.endswith("Save what you can, and restart the PC.") and C.AFTER_THAT not in text and "Alt+F4" not in text
    assert login(pc, kernel(rows(lines, T0 + 100, OLD), last={OLD: T0 + 200})) == [BEFORE_RESTART]
    here = C.at_the_login(C.stops_in(rows(lines))[0], True)
    assert says in here.summary and here.summary.endswith("Restart the PC before you play.") and C.AFTER_THAT not in P.as_text(here)
    f, w, text = why(Pc(pc.home / "b"), lines, T0 + 2990, code=1)
    assert w.cause == "graphics" and "Restart the PC before you play again." in w.summary and STAYS_BLACK in text and C.AFTER_THAT not in text


def test_a_restart_that_takes_ten_seconds_is_read_to_its_end(pc, monkeypatch, readable):
    monkeypatch.setattr(sys.modules[__name__], "rows", lambda lines, at=T0, boot=BOOT, step=0.9, real=rows: real(lines, at, boot, step))
    (p,), _ = now_check(pc, monkeypatch, WHOLE)
    assert C.RESTART not in P.as_text(p) and "no sign that it came back" not in P.as_text(p)


@pytest.mark.parametrize("back", [14.3, 57.8, None])
def test_a_check_in_the_game_waits_for_the_last_word_too(pc, monkeypatch, readable, back):
    """The watcher has waited already. But a card can stop once more just then."""
    monkeypatch.setattr(sys.modules[__name__], "rows", lambda lines, at=T0, boot=BOOT, step=0.1, real=rows: real(lines, at, boot, step) + ([C.Row(at + back, WHOLE[10], boot)] if back else []))
    (p,), _ = now_check(pc, monkeypatch, WHOLE[:6])
    assert ("restart the PC" in p.summary) == (back is None) and 100 + (back or C.LAST_WORD) <= time.time() - T0 <= 100 + max(15, back or C.LAST_WORD) + 2 * C.SETTLE


def test_a_game_that_ends_while_the_check_waits_is_told_as_that(pc, monkeypatch, readable):
    monkeypatch.setattr(W, "read_logs", lambda home, real=W.read_logs, n=[]: (n.append(1), pc.log.write_text("") or pc.ran("5", T0, 104) if len(n) == 3 else None, real(home))[2])
    assert now_check(pc, monkeypatch, WHOLE[:6]) == ([], [])


def test_after_the_cards_memory_was_lost_the_message_speaks_of_what_is_gone(pc, monkeypatch, readable):
    """Steam and the game have mostly ended then, not frozen, and Steam's log cannot say so (KI-335)."""
    (p,), _ = now_check(pc, monkeypatch, WHOLE)
    assert "The driver restarted the card, but open programs lost their picture. If the game or Steam is gone, just start it again." in p.summary and C.RESTART not in P.as_text(p)
    assert 'If "Game X" or Steam is gone, start it again.' in P.as_text(p)


def test_the_message_names_the_game_only_if_it_was_its_picture(pc, monkeypatch, readable):
    """Epic's launcher can be closed before its game, and then its log has no end for it: hours later another program's stop is no news about that game."""
    (p,), _ = now_check(pc, monkeypatch, [x.replace("BLUE PRINCE.exe pid 5000", "kwin_wayland pid 9") for x in PART])
    assert "Game X" not in P.as_text(p) and p.summary.startswith(f"That was at {C.clock(T0 + 100)}, and the driver restarted") and "If the game is frozen" in p.summary


def test_a_report_knows_its_start_of_the_pc():
    """So that the page Problems can say that it's over: "restart the PC" is still there days later. The one about a PC that was restarted says so itself."""
    (s,) = C.stops_in(rows(DEAD))
    dashed = "11111111-1111-1111-1111-111111111111"
    assert [C.in_the_game(s, "X").boot_id, C.at_the_login(s, True).boot_id, C.at_the_login(s, False).boot_id] == [dashed, dashed, ""]
    assert P.parse(C.in_the_game(s, "X").to_json(), P.make_id("graphics", T0)).boot_id == dashed


@pytest.mark.parametrize("name,lines,want,names", CASES, ids=[c[0] for c in CASES])
def test_every_message_fits_on_the_screen_and_says_what_to_do(name, lines, want, names):
    """The desktop shows eight lines of a message: 345 characters with the sentence at its end. A title has 95."""
    (s,) = C.stops_in(rows(lines))
    long = '"' + "A game with the longest name " * 3 + '"'
    for p in (C.in_the_game(s, long), C.in_the_game(s, ""), C.at_the_login(s, True), C.at_the_login(s, False)):
        text = P.as_text(p)
        assert len(W._body(p)) <= 345 and len(p.title) <= 95 and "TGOS" not in p.title + p.summary, (len(W._body(p)), p.summary)
        assert "How sure" not in text and all(len(x) < P.MAX_LINE for q in p.sections for x in q.lines)
        assert [q.heading for q in p.sections] == ["What happened", "What you can do", "Details"]
        assert re.search("start it again|restart the PC|Restart the PC|open your programs again|just play on", p.summary)
    assert "BIOS settings" in C.AGAIN and "Del or F2" in C.AGAIN and 0 < C.AGAIN.index(simple.BITLOCKER) < C.AGAIN.index("Then restart the PC")          # the key first


def test_many_other_lines_of_the_kernel_do_not_hide_the_stop(pc, monkeypatch, readable):
    (p,), _ = now_check(pc, monkeypatch, PART + ["usb 1-2: an error"] * 80)
    monkeypatch.setattr(C, "LINES", 40)
    (p,), _ = now_check(pc, monkeypatch, PART + ["usb 1-2: an error"] * 80)
    assert "ring gfx_0.0.0 timeout" in P.as_text(p)


def test_of_two_cards_the_one_that_did_not_come_back_is_told(pc, monkeypatch, readable):
    other = [x.replace("0000:03:00.0", "0000:0a:00.0") for x in DEAD]
    (p,), _ = now_check(pc, monkeypatch, [x for pair in zip(other, PART[:len(other)]) for x in pair] + PART[len(other):] + PART)
    assert "couldn't restart it" in p.summary
    b = Pc(pc.home / "b")
    assert login(b, kernel(rows(PART, T0, OLD, 0.02), rows(other, T0 + 1, OLD), last={OLD: T0 + 90})) == [BEFORE_RESTART] and "couldn't restart it" in P.as_text(P.read_all(b.home)[0][0])


def test_another_programs_stop_is_told_and_the_notice_notes_it(pc, monkeypatch, readable):
    """The desktop's own work was stopped, or nobody's name was written: the game's picture goes through that, so the player is told."""
    shown, _ = now_check(pc, monkeypatch, [x.replace("BLUE PRINCE.exe pid 5000", "kwin_wayland pid 9") for x in PART])
    assert len(shown) == 1
    given = {}
    monkeypatch.setattr(notice, "show", lambda n, **k: bool(given.update(k) or k["on_sent"]() or True))
    W._tell_card(shown[0], lambda: given.update(noted=True))
    assert given["noted"] and given["on_open"] is W.open_page


def test_the_journal_has_the_report_while_its_message_is_open(pc, monkeypatch, readable):
    """The program then waits for a click for half an hour, and a restart ends it with a signal: what Python still holds back is lost."""
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw))                  # systemd gives no terminal: without a flush it is written only when 8 KB have come
    C.save(C.in_the_game(hung(5000), "Game X"), pc.home)
    assert b"The graphics card stopped responding" in raw.getvalue()
    pc.game("5", "Game X")
    pc.ran("5", T0, 60, code=1)
    there = []
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda p, sent: there.append(b"What you can do" in raw.getvalue().split(b'"Game X" closed')[-1]), kernel(rows(PART, T0 + 50))) == 0 and there == [True]


@pytest.mark.parametrize("name", ["graphics-now-1-steam-5", "graphics-now--steam-5-1", "graphics-login-", "graphics-login-1-2", "graphics-now-1-steam-5-1;x", "graphics-now-1-gog-5-1"])
def test_another_name_is_refused(pc, name):
    assert W.check(name, pc.home, ENTRIES) == 2


# --- at the next login ---------------------------------------------------------------------------------------------------------------------------------------

def login(pc, run, now=T0 + 300, boot=BOOT):
    shown = []
    with pytest.MonkeyPatch.context() as m:
        m.setattr("tgos.dashboard.sources.local_boot_id", lambda: f"{boot[:8]}-{boot[8:12]}-{boot[12:16]}-{boot[16:20]}-{boot[20:]}")
        assert W.check(f"graphics-login-{now}", pc.home, ENTRIES, lambda p, sent: (shown.append(p), sent()), run) == 0
    return [p.title for p in shown]


BEFORE_LOGIN, BEFORE_RESTART = "The graphics card stopped responding before this login", "The graphics card stopped responding before the PC was restarted"


def test_the_login_after_a_black_screen_says_why(pc, readable):
    run = kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 90})
    assert login(pc, run) == [BEFORE_RESTART] and login(pc, run) == []                                 # once
    (p,) = P.read_all(pc.home)[0]
    assert p.kind == "graphics" and C.KEYS in p.summary and "couldn't restart it" in P.as_text(p) and len(p.summary) <= 250
    assert any("--boot=" + OLD in a for a in run.asked)


def test_a_start_that_went_on_after_the_stop_is_not_told(pc, readable):
    assert login(pc, kernel(rows(PART, boot=OLD), last={OLD: T0 + 3 * 3600}), now=T0 + 4 * 3600) == []
    assert login(pc, kernel(rows(PART, boot=OLD), last={})) == []                                      # nobody knows when that start ended
    assert login(pc, kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 90}), now=T0 + 8 * C.DAY) == []


def test_the_login_after_the_desktop_had_ended(pc, readable):
    assert login(pc, kernel(rows(WHOLE)), now=T0 + 60) == [BEFORE_LOGIN]
    assert login(Pc(pc.home / "b"), kernel(rows(WHOLE)), now=T0 + 3600) == []


def test_what_a_notice_in_the_game_said_is_told_again_only_if_the_card_did_not_come_back(pc, readable):
    for lines, want in ((PART, []), (DEAD, [BEFORE_RESTART])):
        home = Pc(pc.home / lines[-1][-4:].strip("-. "))
        C.note(home.home, C.stops_in(rows(lines, boot=OLD))[0], "game")
        assert login(home, kernel(rows(lines, boot=OLD), last={OLD: T0 + 90})) == want


def test_a_stop_that_was_told_at_the_games_end_is_not_told_again(pc, readable):
    pc.game("5", "Game X")
    pc.ran("5", T0, 60, code=1)
    shown = []
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda p, sent: shown.append(sent), kernel(rows(PART, T0 + 55))) == 0
    later = kernel(rows(PART, T0 + 55, OLD), last={OLD: T0 + 300})
    assert len(shown) == 1 and C.told(pc.home) == []           # the desktop has not taken it yet
    shown[0]()
    assert [(x[0], x[2]) for x in C.told(pc.home)] == [(float(T0 + 55), "game")] and login(pc, later) == []
    given = {}
    with pytest.MonkeyPatch.context() as m:
        m.setattr(notice, "show", lambda n, **k: given.update(k) or True)
        W._tell_card(P.Problem("game_quit", "x", P.utc(T0), "t", "s"), shown[0], urgent=False)
    assert given["on_sent"] is shown[0]


def test_what_was_no_reason_for_a_black_screen_is_not_told_at_a_login(pc, readable):
    video = [AMD + "ring vcn_unified_0 timeout, signaled seq=3, emitted seq=5", AMD + "Ring vcn_unified_0 reset succeeded"]
    for lines in (video, [x.replace("BLUE PRINCE.exe", "firefox") for x in PART], [NV + "31, pid=5000, name=game.exe, channel 0x1"]):
        assert login(pc, kernel(rows(lines, boot=OLD), last={OLD: T0 + 90})) == [] and login(pc, kernel(rows(lines))) == []
        assert login(pc, kernel(rows(DEAD, T0 - 100, OLD), rows(lines, boot=OLD), last={OLD: T0 + 90})) == [BEFORE_RESTART]              # and it does not hide an older one that was
        C.told_path(pc.home).unlink()
    assert login(pc, kernel(rows(PART, boot=OLD), last={OLD: T0 + 90})) == [BEFORE_RESTART]            # the driver calls it repaired, and yet the screen can have stayed black


def test_the_whole_log_is_read_for_what_the_first_look_leaves_out(pc, readable):
    """The first look takes no line that only informs, and "GPU reset(1) succeeded!" is one (dev_info)."""
    slow = rows(WHOLE, step=2)
    full, brief = kernel(slow), kernel([r for r in slow if "succeeded!" not in r.text])
    assert login(pc, lambda argv, **k: (brief if any(a.startswith("PRIORITY") for a in argv) else full)(argv, **k), now=T0 + 60) == [BEFORE_LOGIN]
    assert "no sign that it came back" not in P.as_text(P.read_all(pc.home)[0][0])


def began(what, at, boot=OLD, word="Started"):
    return C.Row(T0 + at, f"39f53479d3a045ac8e11786248231fbf {word} {what}", boot)


def test_how_far_a_login_looks(pc, readable):
    assert login(pc, kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 500}), now=T0 + 20 * 3600) == [BEFORE_RESTART]            # the PC was switched off for the night
    assert login(Pc(pc.home / "b"), kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 1200}, units=[began("app-org.kde.konsole-1.scope - Konsole", 900)]), now=T0 + 1500) == []               # it was used for 20 more minutes
    assert login(Pc(pc.home / "c"), kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 500}), now=T0 + 6 * C.DAY) == [BEFORE_RESTART]             # for somebody who plays at weekends
    assert login(Pc(pc.home / "d"), kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 500}), now=T0 + 8 * C.DAY) == [] and C.WEEK == notice.CRASH_DAYS * C.DAY


def test_a_week_is_read_within_limits(pc, readable):
    """A week can hold many stops. Those of a start that went on are not looked at one by one, and where the week takes too long to read, the last day is."""
    many = [r for i in range(60) for r in rows(PART, T0 - i * 7200, OLD)]
    run = kernel(many, rows(DEAD, T0 - 6 * C.DAY, "3" * 32), last={OLD: T0 + 3600, "3" * 32: T0 - 6 * C.DAY + 60})
    assert login(pc, run, now=T0 + 7200) == [BEFORE_RESTART] and len(run.asked) <= 5
    slow = kernel(rows(DEAD, boot=OLD), last={OLD: T0 + 90})

    def week_is_slow(argv, **k):
        since = next((int(a.split("@")[1]) for a in argv if a.startswith("--since")), T0)
        if since < T0 - C.DAY:
            raise subprocess.TimeoutExpired(argv, 20)
        return slow(argv, **k)
    assert login(Pc(pc.home / "b"), week_is_slow) == [BEFORE_RESTART]


def test_a_stop_that_was_told_is_not_news_after_a_week_of_others(pc, readable):
    C.note(pc.home, C.stops_in(rows(DEAD, T0 - 3 * C.DAY, OLD))[0], "login")
    for i in range(60):
        C.note(pc.home, C.Stop(T0 - 2 * C.DAY + 1800 * i, T0 - 2 * C.DAY + 1800 * i, "amdgpu", "x"), "game")
    assert login(pc, kernel(rows(DEAD, T0 - 3 * C.DAY, OLD), last={OLD: T0 - 3 * C.DAY + 60})) == []


@pytest.mark.parametrize("change,told", [({}, []), ({"when": 3 * 3600}, [BEFORE_RESTART]), ({"when": -3600}, [BEFORE_RESTART]),
                                         ({"notice": False}, [BEFORE_RESTART]), ({"panic": False}, [BEFORE_RESTART]),
                                         ({"panic": False, "reason": "too_hot"}, []), ({"panic": False, "reason": "machine_check"}, []),
                                         ({"panic": False, "reason": "unread"}, []), ({"panic": False, "reason": "watchdog"}, [])])           # nobody is told of the first, and after the second the PC went on, so the keys do help
def test_a_crash_of_the_whole_pc_is_told_once(crashed_pc, tmp_path, monkeypatch, readable, change, told):  # noqa: F811
    """The card stops, and a minute later the kernel crashes: one event, and the notice about the crash is the one. The report about the card is kept. The crash is one that tgos-crash-report wrote."""
    crash(crashed_pc)
    (c,) = found(crashed_pc)
    at, b = c["when"] - 60, Pc(tmp_path / "b")
    monkeypatch.setattr(notice, "crashes", lambda: [c | change | {"when": at + change.get("when", 60)}])
    run = kernel(rows(DEAD, at, OLD), last={OLD: at + 90})
    assert login(b, run, now=int(at) + 300) == told and [p.title for p in P.read_all(b.home)[0]] == [BEFORE_RESTART]
    monkeypatch.setattr(notice, "crashes", lambda: [])
    assert login(b, run, now=int(at) + 300) == []              # and later it is no news either


def test_the_next_login_does_not_go_back_to_an_older_stop(pc, readable):
    run = kernel(rows(PART, T0 - 400, OLD), rows(PART, T0 - 250, OLD), rows(DEAD, T0 - 60, OLD), last={OLD: T0})
    assert [login(pc, run, now=T0 + 3600 * i) for i in (1, 2, 3)] == [[BEFORE_RESTART], [], []]
    b = Pc(pc.home / "b")
    run = kernel(rows(PART, T0 - 200), rows(PART, T0 - 60))
    assert [login(b, run, now=T0 + 120 * i) for i in (0, 1)] == [[BEFORE_LOGIN], []]


@pytest.mark.parametrize("later", [20, 45, 70, 100, 119, 300])
def test_a_second_stop_soon_after_one_that_was_told_is_told(pc, readable, later):
    for n, second in enumerate((DEAD, WHOLE)):
        b = Pc(pc.home / str(n))
        C.note(b.home, C.stops_in(rows(PART))[0], "game")
        assert login(b, kernel(rows(PART), rows(second, T0 + later)), now=T0 + later + 30) == [BEFORE_LOGIN]


SLOW = [(0, "ring gfx_0.0.0 timeout, signaled seq=5, emitted seq=7"), (3, "MES(1) failed to respond to msg=RESET"), (12, "Ring gfx_0.0.0 reset failed"), (12.1, "GPU reset begin!. Source:  1"), (19, "GPU reset(1) succeeded!")]


@pytest.mark.parametrize("lines,then", [([(t, AMD + x) for t, x in SLOW], 10), ([(t, NV + "119, pid=5000, name=game.exe, Timeout after 6s of waiting for RPC response from GPU0 GSP!") for t in (0, 6, 12, 18)], 10),
                                        ([(0, NV + "79, GPU has fallen off the bus."), (30, NV + "119, Timeout after 6s of waiting for RPC response from GPU0 GSP!")], 10)])
def test_a_stop_that_goes_on_after_its_notice_is_told_once(pc, readable, lines, then):
    """The driver tries a part of the card first, then all of it, and writes a line for each: that is one stop."""
    all_ = [C.Row(T0 + 900 + t, x, BOOT) for t, x in lines]
    C.note(pc.home, C.stops_in([r for r in all_ if r.at <= T0 + 900 + then])[0], "game")
    assert login(pc, kernel(all_), now=T0 + 940) == []
    f, w, _ = why(pc, [], T0, lasted=935, run=kernel(all_), code=1)
    assert w.cause == "graphics" and f.graphics_told and not w.notify


def test_of_two_cards_a_login_tells_the_one_that_did_not_come_back(pc, readable):
    other = [x.replace("0000:03:00.0", "0000:0a:00.0") for x in WHOLE]
    run = kernel(rows(DEAD, T0, OLD), rows(other, T0 + 10, OLD), last={OLD: T0 + 60})
    assert [login(pc, run, now=T0 + 300 * i) for i in (1, 2)] == [[BEFORE_RESTART], []] and "couldn't restart it" in P.as_text(P.read_all(pc.home)[0][0])


def test_a_stop_that_was_told_does_not_hide_the_next_one(pc, readable):
    C.note(pc.home, C.stops_in(rows(PART, boot=OLD))[0], "game")
    assert login(pc, kernel(rows(PART, boot=OLD), rows(PART, T0 + 600, OLD), last={OLD: T0 + 700}), now=T0 + 900) == [BEFORE_RESTART]


def test_the_report_is_on_the_disk_and_a_login_tells_one_stop_and_notes_only_what_was_shown(pc, monkeypatch, readable):
    synced = []
    monkeypatch.setattr(P.os, "fsync", lambda fd: synced.append(os.fstat(fd).st_size))
    run = kernel(rows(DEAD, boot=OLD), rows(WHOLE, T0 + 200, OLD), last={OLD: T0 + 290})
    W.set_notices(pc.home, False)
    assert login(pc, run, now=T0 + 500) == [] and len(synced) == 3 and all(synced) and C.told(pc.home) == []                       # nothing was shown, so nothing was told
    W.set_notices(pc.home, True)
    assert login(pc, run, now=T0 + 500) == [BEFORE_RESTART] and [(x[0], x[2]) for x in C.told(pc.home)] == [(float(T0 + 200), "login")]              # the newest one, and no second


def test_the_file_of_told_stops_stays_small_and_survives_rubbish(pc):
    C.told_path(pc.home).parent.mkdir(parents=True)
    C.told_path(pc.home).write_bytes(b"\xff\xff x\n1 2 game\nxx 1 login\n5 6 elsewhere\n7 login\n")
    assert [(x[0], x[2]) for x in C.told(pc.home)] == [(1.0, "game")]
    for i in range(C.KEEP + 20):
        C.note(pc.home, C.Stop(T0 + 1000 * i, T0 + 1000 * i, "xe", "x"), "login")
    assert len(C.told(pc.home)) == C.KEEP


def test_the_watcher_asks_once_for_each_login(pc, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr("tgos.dashboard.sources.local_boot_id", lambda: "b")
    asked = []
    for _ in range(2):                                         # systemd starts the watcher again after an error
        W.watch(pc.home, ended=asked.append, sleep=lambda s: None, turns=1, log=Lines())
    assert len(asked) == 1 and re.fullmatch(r"graphics-login-[0-9]+", asked[0])
    for number in ("7", "7", "8"):                             # another login of the same start: the mark of the first one can still be there
        monkeypatch.setenv("XDG_SESSION_ID", number)
        W.watch(pc.home, ended=asked.append, sleep=lambda s: None, turns=1, log=Lines())
    assert len(asked) == 3
    monkeypatch.setenv("XDG_SESSION_ID", "../../x")            # not a path
    W.watch(pc.home, ended=asked.append, sleep=lambda s: None, turns=1, log=Lines())
    assert sorted(p.name for p in (tmp_path / "run/tgos").iterdir()) == ["graphics-login--b", "graphics-login-7-b", "graphics-login-8-b", "graphics-login-x-b"]
    ran = []
    W.start_check(asked[0], run=lambda argv, **k: ran.append(argv))
    assert ran[0][-1] == f"tgos-game-check@{asked[0]}.service"


@pytest.mark.parametrize("login,listens,epic", [(T0 - 100, True, False), (T0 + 100, False, False), (T0 - 5000, True, True)])
def test_a_watcher_that_was_started_again_listens_for_the_game_that_runs(pc, monkeypatch, tmp_path, clock, login, listens, epic):
    """A game that began since the login still runs. For one from before it, Steam's log only has no end."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("XDG_SESSION_ID", "7")
    monkeypatch.setattr("tgos.dashboard.sources.local_boot_id", lambda: "b")
    (tmp_path / "run/tgos").mkdir(parents=True)
    mark = tmp_path / "run/tgos/graphics-login-7-b"
    mark.touch()
    os.utime(mark, (login, login))
    monkeypatch.setattr(W.time, "time", lambda: T0 + 500)
    pc.log.write_text(f'[{stamp(T0)}] AppID 5 adding PID 5000 as a tracked process "x waitforexitandrun /x/game.exe"\n')
    if epic:                                                   # another game of this login, which has ended: its log is read after Steam's
        (pc.epic / "logs").mkdir(parents=True)
        (pc.epic / "logs/EpicGamesLauncher_2026-12-16_04-00-00.log").write_text("\n".join(epic_lines(T0 - 3000, 1200)) + "\n")
    asked, log = [], Lines()
    log.next = rows(PART, T0 + 501)
    W.watch(pc.home, ended=asked.append, sleep=lambda s: setattr(clock, "t", clock.t + C.SETTLE), turns=3, log=log)
    assert asked == ([f"graphics-now-{T0 + 501}-steam-5-{T0}"] if listens else [])


# --- the report's folder, and the notice -----------------------------------------------------------------------------------------------------------------------

def test_reports_of_one_kind_do_not_push_out_another(tmp_path):
    """Ten reports of one game are kept. A game without a Latin letter in its name has none in the report's name, and the card has none either."""
    for i in range(12):
        P.save(P.Problem("graphics", P.make_id("graphics", T0 + i), P.utc(T0 + i), "t", "s"), tmp_path)
        P.save(P.Problem("game_quit", P.make_id("game/\u6e38\u620f", T0 + i), P.utc(T0 + i), "t", "s"), tmp_path)
    assert sorted(x.kind for x in P.read_folder(tmp_path, os.geteuid())[0]) == ["game_quit"] * P.KEEP_OF_ONE + ["graphics"] * P.KEEP_OF_ONE


def test_a_report_about_the_card_belongs_into_the_players_folder(tmp_path, monkeypatch):
    synced = []
    real = os.fsync
    monkeypatch.setattr(P.os, "fsync", lambda fd: (synced.append(fd), real(fd)))
    p = C.in_the_game(hung(5000), "Game X")
    P.save(p, tmp_path / "mine", sync=True)
    assert len(synced) == 3 and [x.kind for x in P.read_folder(tmp_path / "mine", os.geteuid())[0]] == ["graphics"]
    found, bad = P.read_folder(tmp_path / "mine", os.geteuid(), by_root=True)
    assert found == [] and "does not belong" in bad[0]
    P.save(p, tmp_path / "again")
    assert len(synced) == 3


class Bus:
    """The desktop's notification service, as far as notice.show() uses it."""
    def __init__(self):
        self.calls, self.timers, self.handler = [], [], None

    def signal_subscribe(self, *a):
        self.handler = a[-1]

    def call_sync(self, _n, _p, _i, member, args, *rest):
        self.calls.append((member, args))
        self.calls[-1] = member, copy.deepcopy(args)
        return types.SimpleNamespace(unpack=lambda: (["body"],) if member == "GetCapabilities" else (7,))


def fake_gi(bus):
    loop = types.SimpleNamespace(run=lambda: [f() for _, f in sorted(bus.timers, key=lambda t: t[0])], quit=lambda: None)
    glib = types.SimpleNamespace(MainLoop=lambda: loop, Variant=lambda t, v: (t, v), VariantType=lambda t: t, markup_escape_text=lambda t, n: t, timeout_add_seconds=lambda s, f: bus.timers.append((s, f)))
    gio = types.SimpleNamespace(bus_get_sync=lambda *a: bus, BusType=types.SimpleNamespace(SESSION=1), DBusSignalFlags=types.SimpleNamespace(NONE=0), DBusCallFlags=types.SimpleNamespace(NONE=0))
    return gio, glib


@pytest.mark.parametrize("urgent", [True, False])
def test_the_notice_is_shown_over_a_game_and_taken_away_again(urgent):
    bus = Bus()
    assert notice.show(notice.LoginNotice("t", "b", on_screen=60, urgent=urgent), fake_gi(bus))
    sent = next(a for m, a in bus.calls if m == "Notify")[1]
    assert sent[6]["urgency"] == ("y", 2 if urgent else 1)
    again = [a[1] for m, a in bus.calls if m == "Notify"][1:]
    assert [(x[1], x[3:5], x[6]["urgency"], x[7]) for x in again] == ([(7, ("t", "b"), ("y", 1), 1000)] if urgent else []) and (60 in [s for s, _ in bus.timers]) == urgent
    assert "CloseNotification" not in [m for m, _ in bus.calls]              # Plasma would forget it: only what runs out stays in its history


def test_the_card_is_told_urgently_and_tried_again(monkeypatch):
    shown = []
    monkeypatch.setattr(notice, "show", lambda n, **k: (shown.append(n), len(shown) == 3)[1])
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    W._tell_card(C.in_the_game(hung(5000), "Game X"), lambda: None)
    assert len(shown) == 3 and shown[0].urgent and shown[0].page == "problems" and shown[0].on_screen == W.ON_SCREEN


def test_the_end_of_a_game_is_tried_again_too(pc, monkeypatch, readable):
    pc.game("5", "Game X")
    pc.ran("5", T0, 60, code=1)
    shown = []
    monkeypatch.setattr(notice, "show", lambda n, **k: (shown.append(n), len(shown) == 3 and (k["on_sent"](), True)[1])[1])
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, run=kernel(rows(PART, T0 + 55))) == 0
    assert len(shown) == 3 and not shown[0].urgent and [(x[0], x[2]) for x in C.told(pc.home)] == [(float(T0 + 55), "game")]


@pytest.mark.parametrize("meanwhile", ["ended", "told", None])
def test_a_notice_that_waits_for_the_desktop_is_dropped_when_it_is_no_news(pc, monkeypatch, readable, meanwhile):
    now_check(pc, monkeypatch, PART, notices=False)
    W.set_notices(pc.home, True)
    tries = []

    def show(n, **k):
        tries.append(n)
        if meanwhile == "ended":
            pc.ran("5", T0, 104)
        elif meanwhile == "told":
            C.note(pc.home, C.stops_in(rows(PART, T0 + 100))[0], "game")
        return len(tries) == 3
    monkeypatch.setattr(notice, "show", show)
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    assert W.check(f"graphics-now-{T0 + 100}-steam-5-{T0}", pc.home, ENTRIES, run=kernel(rows(PART, T0 + 100))) == 0
    assert len(tries) == (1 if meanwhile else 3)


def test_the_units_say_what_they_do():
    watch = (REPO / "image/files/usr/lib/systemd/user/tgos-game-watch.service").read_text()
    assert "kernel's log" in watch and int(re.search(r"TasksMax=(\d+)", watch)[1]) >= 4


# --- the second round of edge cases (E-815) -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lines,back,code,lasted,told", [
    (DEAD, [], 1, 9, True), (DEAD, [], 0, 9, False), (DEAD, [], 1, 4000, False), (WHOLE, [], 1, 9, False), (DEAD, WHOLE, 1, 9, False), ([NV + "79, GPU has fallen off the bus."], [], 1, 9, True)],
    ids=["the card is gone", "the game ended well", "the game ran for an hour", "the card came back", "the card came back later", "NVIDIA"])
def test_a_card_that_did_not_come_back_before_the_game_was_started(pc, monkeypatch, readable, lines, back, code, lasted, told):
    """The player starts the game again, or another one, without a restart of the PC."""
    monkeypatch.setattr(W.time, "time", lambda: T0 + lasted + 10.0)
    monkeypatch.setattr(L, "pc_started", lambda *_: T0 - 5000.0)
    pc.game("5", "Game X")
    pc.ran("5", T0, lasted, code=code)
    shown = []
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda p, *_: shown.append(p), kernel(rows(lines, T0 - 400), rows(back, T0 - 200)), lambda _: None) == 0
    assert any("the graphics card hasn't come back" in p.title for p in shown) == told
    if told:
        assert "Restart the PC before you play again." in shown[0].summary and f"stopped responding at {C.clock(T0 - 400)}, before you started the game" in shown[0].summary


@pytest.mark.parametrize("first,flood", [(NV + "79, GPU has fallen off the bus.", "NVRM: nvAssertOkFailedNoLog: Assertion failed"), (AMD + "device lost from bus!", AMD + "[drm] *ERROR* failed to write reg 2890 wait reg 28a2")])
@pytest.mark.parametrize("many", [1500, 2500, 9000])
def test_a_card_that_is_gone_and_a_flood_of_its_driver(readable, first, flood, many):
    run = kernel(rows([first], T0), rows([flood] * many, T0 + 1, step=0.01))
    found = C.stops(T0 - 60, T0 + 200, run)
    assert [(s.at, s.state) for s in found] == [(T0, "failed")] and len(run.asked) == 1 + (many > C.LINES)
    assert all(re.search(C.OPENS, x) for x in (*DEAD, *WHOLE, *PART, NV + "79, x", NV + "154, x") if C.meaning(x) and C.meaning(x)[2] & {"begin", "ok", "lost", "open"})
    assert not re.search(C.OPENS, flood)


def test_a_card_that_is_gone_and_long_lines_of_its_driver(readable):
    """What is read of the log is cut by its size too, long before there are so many lines."""
    dead, flood = rows([AMD + "device lost from bus!"], T0), rows([AMD + "[drm] *ERROR* failed to write reg 2890 wait reg 28a2 " + "x" * 200] * 1500, T0 + 1, step=0.01)
    whole = kernel(dead, flood)

    def run(argv, **k):
        r = whole(argv, **k)
        return types.SimpleNamespace(returncode=None, stdout="".join(r.stdout.splitlines(True)[:900]) + '{"MESSAGE": "cut', stderr="") if "--reverse" in argv else r
    assert [(s.at, s.state) for s in C.stops(T0 - 60, T0 + 200, run)] == [(T0, "failed")]


def test_a_program_that_runs_on_beside_one_that_was_closed_again(pc, monkeypatch):
    """A second one of Steam's was started and closed. systemd knows that the first one still runs, so the watcher goes on listening for its graphics card."""
    clock, asked, there = [1000.0], [], ["5"]
    monkeypatch.setattr(W.time, "time", lambda: T0)
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(L, "unit_runs", lambda unit: asked.append(unit) or any(unit == f"app-steam-app{x}-*.scope" for x in there))
    w = W.Watcher(pc.home, lambda s: None)
    begin = lambda app, at, pid: f'[{stamp(at)}] AppID {app} adding PID {pid} as a tracked process "x waitforexitandrun /x/{app}.exe"\n'  # noqa: E731
    pc.log.write_text(begin(5, T0 + 10, 20) + begin(6, T0 + 20, 30))
    w.look()
    assert w.runs().app == "6" and asked == []
    with pc.log.open("a") as f:
        f.write(f"[{stamp(T0 + 30)}] AppID 6 no longer tracking PID 30, exit code 0\n[{stamp(T0 + 30)}] Remove 6 from running list\n")
    w.look()
    assert w.runs().app == "5" and w.runs().app == "5" and len(asked) == 1           # not at each look
    there.clear()
    clock[0] += 60
    assert w.runs() is None


@pytest.mark.parametrize("answer,runs", [("ActiveState=active\n", True), ("ActiveState=inactive\n\nActiveState=active\n", True), ("ActiveState=inactive\n", False), ("", False)])
def test_whether_a_unit_runs(answer, runs):
    say = lambda rc: lambda *a, **k: types.SimpleNamespace(returncode=rc, stdout=answer, stderr="")  # noqa: E731
    assert L.unit_runs("x", say(0)) == runs and not L.unit_runs("x", say(1))


# --- a card that doesn't wake up (GM-01, KI-563) ----------------------------------------------------------------------------------------------------------------------

SLEPT, ALONE = "The graphics card didn't wake up with the PC", "The graphics card didn't wake up"


@pytest.mark.parametrize("lines", [ASLEEP, [I915 + "Failed to re-initialize GPU[0], declaring it wedged!"], [WEDGED], [XE + "*ERROR* Tile0: GT0: resume failed (-ETIMEDOUT)"], [RM_INIT, RM_INIT]],
                         ids=["amdgpu", "i915", "i915 like at the start", "xe", "NVIDIA"])
def test_a_card_that_does_not_wake_up_with_the_pc(pc, readable, lines):
    """No line says that anything was restarted. "It may not go on after a sleep, start it again" was the advice, and nothing at the login."""
    log = [rows([W.WOKE], T0 + 2985, OLD), rows(lines, T0 + (2984 if lines != [RM_INIT, RM_INIT] else 2986), OLD)]                  # the drivers start their cards before the kernel writes that the PC is awake
    f, w, text = why(pc, [], T0, run=kernel(*log), code=1)
    assert w.title == '"Game X" closed after 50 minutes: the graphics card didn\'t wake up with the PC' and "the driver couldn't restart it" in w.summary and "Restart the PC before you play again." in w.summary
    assert "shut the PC down instead of letting it sleep" in text and "stopped responding" not in text and "ray tracing" not in text
    assert login(pc, kernel(*log, last={OLD: T0 + 3100}), now=T0 + 3200) == [SLEPT]
    p = next(p for p in P.read_all(pc.home)[0] if p.kind == "graphics")
    assert "The restart gave the card a fresh start, so just play on." in p.summary and "the graphics card didn't wake up with the PC, and the driver couldn't restart it" in P.as_text(p)
    assert login(Pc(pc.home / "b"), kernel(*[[C.Row(r.at, r.text, BOOT) for r in g] for g in log]), now=T0 + 3100) == [SLEPT]


def test_a_card_that_does_not_wake_up_by_itself(pc, monkeypatch, readable):
    """A driver switches off a card that nothing needs. No sleep of the PC is named that there was not: not if it had slept long before that, either."""
    for other in ([], rows([W.WOKE], T0 - 300, OLD), rows([W.WOKE], T0 + 90)):
        assert login(Pc(pc.home / str(len(other) + len(list(pc.home.iterdir())))), kernel(rows(ASLEEP, T0, OLD), other, last={OLD: T0 + 200})) == [ALONE]
    assert login(Pc(pc.home / "soon"), kernel(rows([W.WOKE], T0 - 40, OLD), rows(ASLEEP, T0, OLD), last={OLD: T0 + 200})) == [SLEPT]
    assert [s.slept for at in (T0 - 100, T0 - 40) for s in C.stops_in(rows([W.WOKE], at) + rows(ASLEEP))] == [False, True]
    (p,), _ = now_check(pc, monkeypatch, ASLEEP)
    assert p.title == ALONE and p.summary.endswith("and the driver couldn't restart it. Save what you can, and restart the PC.") and C.AGAIN in P.as_text(p) and "sleep" not in P.as_text(p)


def test_the_lines_of_the_development_pc(pc, readable):
    """E-120: the card was switched off at 00:40, and the driver tried to start it from 00:44:51 on. The file has the first 45 lines of each of the two starts, and the count of the rest."""
    text = (REPO / "evidence/fixes/real-pc/display-wake/kernel-log-failures.txt").read_text()
    found = [(time.mktime(time.strptime(m[1], "%Y-%m-%dT%H:%M:%S")), m[2]) for m in re.finditer(r"(?m)^(\S{19})-06:00 kernel: (.*)$", text)]
    real = [C.Row(at, x, OLD) for at, x in found]
    (s, *more) = C.stops_in(real)
    assert not more and (s.driver, s.state, s.waking, s.slept) == ("amdgpu", "failed", True, False) and s.words[0] == "resume of IP block <gfx_v12_0> failed -110"
    end = real[-1].at + 60
    assert login(pc, kernel(real, last={OLD: end}), now=int(end) + 60) == [ALONE]


NEVER = [T0 - 7200 + x for x in (0, 3, 400)]                      # at the PC's start, and again when something wants the card


@pytest.mark.parametrize("fails,woke,lost", [
    ([5, 6], [0], True), ([5, 170, 300], [0], True), ([-3, 1], [0], True),
    ([5], [0], False),                                             # the next try can have worked
    ([5, 6], [], False), ([5, 6], [900], False),                   # no sleep before it
    ([300, 301], [0], False), ([5, 400], [0], False),              # that was not because of the sleep, or two single tries
    ([*[x - T0 for x in NEVER], 5, 6, 7], [0], False),             # a card that never worked
    ([-300, 5, 6], [0], False), ([-86000, 5, 6], [0], False)])
def test_nvidias_line_counts_only_for_a_card_that_worked_before_a_sleep(pc, readable, fails, woke, lost):
    """It is written on each try, also for a card that can't be used at all on this PC. And one try can fail and the next one work."""
    log = sorted([C.Row(T0 + 500 + x, RM_INIT, OLD) for x in fails] + [C.Row(T0 + 500 + x, W.WOKE, OLD) for x in woke] + rows([RM_INIT] * 5, T0 - 90000), key=lambda r: r.at)      # and another start of the PC, long ago
    shown = login(pc, kernel(log, last={OLD: T0 + 900, BOOT: T0 + 950}), now=T0 + 1000)
    assert shown == ([SLEPT] if lost else [])
    f, w, _ = why(Pc(pc.home / "b"), [], T0, run=kernel(log), lasted=500 + max(fails) + 5, code=1)
    assert w.cause == ("graphics" if lost else "wake" if woke and 0 <= max(fails) - woke[0] + 5 <= W.WOKE_BEFORE else "error")


def test_intels_line_counts_only_after_a_sleep(pc, readable):
    """i915 has the same words for a chip that it can't use from the PC's start on."""
    boot = rows([I915 + "*ERROR* GT0: Failed to initialize GPU, declaring it wedged!"], T0 - 3000, OLD)
    after = rows([WEDGED], T0 + 10, OLD) + rows([W.WOKE], T0 + 11, OLD)
    assert login(pc, kernel(boot, after, last={OLD: T0 + 60})) == [] and login(pc, kernel(boot, last={OLD: T0 - 2900})) == []
    assert login(pc, kernel(after, last={OLD: T0 + 60})) == [SLEPT]


def test_a_look_at_the_whole_start_costs_one_question(readable):
    run = kernel(rows([W.WOKE, RM_INIT, RM_INIT]))
    assert [s.slept for s in C.stops(T0 - 5, T0 + 5, run)] == [True]
    (_, argv) = run.asked
    assert f"_BOOT_ID={BOOT}" in argv and "--since=@0" in argv and f"--lines=+{C.LINES}" in argv and "_TRANSPORT=kernel" in argv
    run = kernel(rows(DEAD + WHOLE + ASLEEP))
    assert C.stops(T0 - 5, T0 + 5, run) and len(run.asked) == 1


def test_a_card_that_was_back_a_moment_later():
    (s,) = C.stops_in(rows([W.WOKE, *ASLEEP]))
    assert C.did(s) == "didn't wake up with the PC" and C.how(s) == "the driver couldn't restart it" and C.again(s) != C.AGAIN
    (s,) = C.stops_in(rows([W.WOKE, *ASLEEP, *BACK]))
    assert s.fine and C.did(s) == "stopped responding" and C.how(s) == "the driver restarted it"
    assert C.stops_in(rows(BACK + [W.WOKE] + BACK)) == []


@pytest.mark.parametrize("lines", [ASLEEP, [WEDGED], [XE + "*ERROR* Tile0: GT0: resume failed (-ETIMEDOUT)"], [RM_INIT, RM_INIT]], ids=["amdgpu", "i915", "xe", "NVIDIA"])
def test_a_card_after_the_next_sleep(readable, lines):
    """It can be back then, however long that took. Only amdgpu writes so. Of the others nobody knows it, unless the driver says once more that it couldn't start the card."""
    first = rows([W.WOKE, *lines, W.WOKE], T0)
    (s,) = C.stops_in(first, kernel(first))
    assert s.state == "failed" and s.slept
    later = [*first, *rows([W.WOKE], T0 + 3600)]
    (s,) = C.stops_in(later, kernel(later))
    assert (s.state, C.did(s), C.how(s), s.seen) == ("open", "didn't wake up with the PC", "there's no sign that it came back", first[-2].at)
    once_more = [*later, *rows([W.WOKE, *lines, W.WOKE], T0 + 7200)]
    assert [s.state for s in C.stops_in(once_more, kernel(once_more))] == ["open", "failed"]
    if lines == ASLEEP:
        for wake in ([], [W.WOKE]):                            # by itself, or with the PC
            (s,) = C.stops_in([*first, *rows([*BACK, *wake], T0 + 3600), *rows(BACK, T0 + 7200)])
            assert s.fine and s.last == T0 + 3600                      # and an ordinary wake-up after that is none of its lines
    other = [*first, *rows([*BACK, W.WOKE], T0 + 3600, OLD)]              # the next start of the PC says nothing about this one
    assert [s.state for s in C.stops_in(other, kernel(other))] == ["failed"]
    gone = [*rows([W.WOKE, *ASLEEP, AMD + "device lost from bus!"], T0), *rows([*BACK, W.WOKE], T0 + 3600)]
    assert [(s.state, s.gone) for s in C.stops_in(gone)] == [("failed", True)]
    assert [s.state for s in C.stops_in([*rows(DEAD), *rows([W.WOKE], T0 + 3600)])] == ["failed"]                      # it was no sleep that had stopped it: a PC with a dead card can go to sleep by itself
    assert [s.state for s in C.stops_in([*rows(DEAD), *rows([*BACK, W.WOKE], T0 + 3600)])] == ["recovered"]


INTEL = [I915 + "Failed to re-initialize GPU[0], declaring it wedged!"]


@pytest.mark.parametrize("lines,since,own,told", [
    (ASLEEP, [], [], True), (ASLEEP, BACK, [], False), (ASLEEP, [*BACK, W.WOKE], [], False), (ASLEEP, [W.WOKE], [], False),
    (DEAD, [], [], True), (DEAD, BACK, [], False), (INTEL, [], [], True), (INTEL, [W.WOKE], [], False), ([XE + "*ERROR* Tile0: GT0: resume failed (-ETIMEDOUT)"], [], [], True),
    ([RM_INIT, RM_INIT], [], [], False), ([RM_INIT, RM_INIT], [], [RM_INIT], True), ([RM_INIT, RM_INIT], [W.WOKE], [RM_INIT], False),       # its driver tries again for each program that wants the card
    ([RM_INIT, RM_INIT, NV + "79, GPU has fallen off the bus."], [], [], True)])
def test_a_game_long_after_a_wake_up_that_failed(pc, monkeypatch, readable, lines, since, own, told):
    """45 minutes after the card had come back, a game that ended early was told as "the graphics card hasn't come back", with the advice to restart the PC."""
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    monkeypatch.setattr(L, "pc_started", lambda *_: T0 - 20000.0)
    f, w, text = why(pc, [], T0, run=kernel(rows([W.WOKE, *lines], T0 - 3000), rows(since, T0 - 2700), rows(own, T0 + 20)), lasted=100, code=1)
    assert (w.cause, "the graphics card hasn't come back" in w.title) == (("graphics", True) if told else ("error", False)), text


def test_the_login_after_a_card_that_the_next_sleep_brought_back(pc, readable):
    failed = rows([*ASLEEP, W.WOKE], T0, OLD)
    for n, (at, end) in enumerate([(100, 500), (300, 550), (300, 5 * 3600), (4 * 3600, 5 * 3600), (5 * 3600 - 60, 5 * 3600)]):
        assert login(Pc(pc.home / str(n)), kernel(failed, rows([*BACK, W.WOKE], T0 + at, OLD), last={OLD: T0 + end}), now=T0 + end + 60) == []
    assert login(Pc(pc.home / "never"), kernel(failed, last={OLD: T0 + 5 * 3600}), now=T0 + 5 * 3600 + 60) == [SLEPT]
    again = [rows([*INTEL, W.WOKE], T0, OLD), rows([W.WOKE], T0 + 300, OLD)]                    # and here nobody knows it
    assert login(Pc(pc.home / "hours"), kernel(*again, last={OLD: T0 + 5 * 3600}), now=T0 + 5 * 3600 + 60) == []
    b = Pc(pc.home / "soon")
    assert login(b, kernel(*again, last={OLD: T0 + 500})) == [SLEPT] and "didn't wake up with the PC, and there's no sign that it came back. Soon after that" in P.as_text(P.read_all(b.home)[0][0])


# --- a card that died while nobody was there (GM-19, KI-563) ----------------------------------------------------------------------------------------------------------

GONE = [[NV + "79, GPU has fallen off the bus."], [XE + "*ERROR* CRITICAL: Xe has declared device 0000:03:00.0 as wedged."], [AMD + "device lost from bus!"], [NV + "154, GPU recovery action changed from 0x0 (None) to 0x2 (Node Reboot)"]]


@pytest.mark.parametrize("lines", [*GONE, DEAD, ASLEEP], ids=["NVIDIA", "xe", "amdgpu", "NVIDIA 154", "a restart that failed", "asleep"])
@pytest.mark.parametrize("end,when", [(8 * 3600, "About 8 hours after that"), (18 * 60, "18 minutes after that"), (119 * 60, "119 minutes after that"), (9 * 60, "Soon after that")])
def test_a_card_that_died_while_nobody_was_there(pc, readable, lines, end, when):
    """At 01:00, with a black screen at 09:00. The login said nothing if more than ten minutes lay between the two."""
    run = kernel(rows(lines, T0, OLD), last={OLD: T0 + end})
    (title,) = login(pc, run, now=T0 + end + 60)
    text = P.as_text(P.read_all(pc.home)[0][0])
    assert title in (BEFORE_RESTART, ALONE) and f"{when} the PC was restarted or switched off." in text and login(pc, run, now=T0 + end + 600) == []


@pytest.mark.parametrize("lines", [PART, WHOLE, [AMD + "[drm] *ERROR* ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2"], WAITS], ids=["a part", "the whole card", "no last word", "NVIDIA 119"])
def test_a_card_that_the_driver_does_not_call_lost_is_no_news_hours_later(pc, readable, lines):
    assert login(pc, kernel(rows(lines, T0, OLD), last={OLD: T0 + 8 * 3600}), now=T0 + 9 * 3600) == []


@pytest.mark.parametrize("unit,silent", [
    (began("app-steam-app570-4711.scope - Dota 2", 3600), True), (began("app-steam-app570-4711.scope - Dota 2", 2), True), (began("app-steam-app570-4711.scope - Dota 2", 100), True), (began("app-org.mozilla.firefox-9.scope - Firefox", 3600), True), (began("graphical-session.target - Current graphical user session.", 3600, word="Reached target"), True),
    (began("dbus-:1.2-org.kde.Shutdown@0.service.", 3600), True),
    (began("app-org.kde.kalendarac@autostart.service - Reminders", 3600), False), (began("dbus-:1.2-org.kde.kdeconnect@0.service", 3600), False), (began("sysstat-collect.service - system activity accounting tool", 3600), False),
    (began("app-steam-app570-4711.scope - Dota 2", -3600), False), (began("app-steam-app570-4711.scope - Dota 2", 3600, BOOT), False)])
def test_a_card_that_was_used_after_its_driver_gave_up(pc, readable, unit, silent):
    """"GPU Recovery Failed" alone doesn't prove a dead card. Where the driver asks for a restart itself, nothing takes that back."""
    end = {OLD: T0 + 8 * 3600}
    assert login(pc, kernel(rows(DEAD, T0, OLD), last=end, units=[unit]), now=T0 + 9 * 3600) == ([] if silent else [BEFORE_RESTART])
    for n, lines in enumerate(GONE):
        assert login(Pc(pc.home / str(n)), kernel(rows(lines, T0, OLD), last=end, units=[unit]), now=T0 + 9 * 3600) == [BEFORE_RESTART]


def test_lines_about_the_screen_for_hours_after_the_stop_dont_make_it_soon(pc, readable):
    """The driver goes on waiting for the screen until the restart. The words are about the stop."""
    late = [C.Row(T0 + 10 * i, FLIPS["amdgpu"], OLD) for i in range(1, 720)]
    assert login(pc, kernel(rows(DEAD, T0, OLD), late, last={OLD: T0 + 7260}), now=T0 + 7300) == [BEFORE_RESTART]
    assert "About 2 hours after that the PC was restarted or switched off." in P.as_text(P.read_all(pc.home)[0][0])


def test_a_card_that_stopped_and_came_back_after_that_was_no_dead_one(pc, readable):
    assert login(pc, kernel(rows(DEAD, T0, OLD), rows(PART, T0 + 3600, OLD), last={OLD: T0 + 8 * 3600}), now=T0 + 9 * 3600) == []
    other = [x.replace("0000:03:00.0", "0000:0a:00.0") for x in PART]
    assert login(pc, kernel(rows(DEAD, T0, OLD), rows(other, T0 + 3600, OLD), last={OLD: T0 + 8 * 3600}), now=T0 + 9 * 3600) == [BEFORE_RESTART]


def test_a_journal_without_an_answer_tells_nothing_about_hours_ago(pc, readable):
    run = kernel(rows(DEAD, T0, OLD), last={OLD: T0 + 8 * 3600})

    def slow(argv, **k):
        if L.UNIT_STARTED in argv:
            raise subprocess.TimeoutExpired(argv, 20)
        return run(argv, **k)
    assert login(pc, slow, now=T0 + 9 * 3600) == []


def test_the_same_start_hours_later(pc, readable):
    """The desktop went with the card, and somebody logs in the next morning without a restart. Only the driver's own word that a restart is needed still counts then."""
    assert login(pc, kernel(rows(GONE[0])), now=T0 + 8 * 3600) == [BEFORE_LOGIN]
    (p,) = P.read_all(pc.home)[0]
    assert p.summary == f"That was on {notice.on_the_clock(T0)}, and only a restart of the PC brings it back. Restart the PC before you play."
    assert login(Pc(pc.home / "b"), kernel(rows(DEAD)), now=T0 + 8 * 3600) == []


# --- a screen that stopped, and no line about the card (GM-05, KI-563) --------------------------------------------------------------------------------------------------

FROZE = "The graphics card stopped updating the screen before the PC was restarted"
FLIPS = {"amdgpu": AMD + "[drm] *ERROR* [CRTC:424:crtc-0] flip_done timed out", "both words": AMD + "[drm] *ERROR* [CRTC:424:crtc-0] hw_done or flip_done timed out",
         "i915": I915 + "*ERROR* [CRTC:80:pipe A] flip_done timed out",
         "xe": XE + "*ERROR* [CRTC:80:pipe A] flip_done timed out", "NVIDIA": "nvidia-modeset: ERROR: GPU:0: Error while waiting for GPU progress: 0x0000c67d:0 2:0:4048:4040",
         "nvidia-drm": "[nvidia-drm] [GPU ID 0x00000100] Flip event timeout on head 0"}
PROCESSOR = AMD + "[drm] *ERROR* dc_dmub_srv_log_diagnostic_data: DMCUB error - collecting diagnostic data"
STOPPED, STOPPING = "9d1aaa27d60140bd96365438aad20286", "de5b426a63be47a7b6ac3eaac82e2f6f"


def frozen(pc, times, end, line=FLIPS["amdgpu"], units=(), more=(), boot=OLD, run=lambda x: x):
    """What the login says about these lines, with the end of that start of the PC."""
    return login(pc, run(kernel([C.Row(T0 + t, line, boot) for t in times], *more, last={OLD: T0 + end}, units=units)), now=T0 + end + 60)


def test_an_error_of_the_screens_processor_only_adds_to_a_screen_that_stopped(pc, readable):
    """A command to the small processor that runs the screens had failed. That line says nothing about a picture that was not shown."""
    line = lambda *at: [C.Row(T0 + x, PROCESSOR, OLD) for x in at]  # noqa: E731
    assert frozen(pc, [], 90, more=[line(0, 10, 20)]) == [] and frozen(pc, [0, 10], 90, more=[line(20, 30)]) == []
    assert C.signs_in(line(0, 10, 20), []) == [] and C.stops_in(line(0, 10, 20)) == []
    assert frozen(pc, [0, 10, 20], 90, more=[line(-5, 30)]) == [FROZE] and f'"{PROCESSOR.removeprefix(AMD)}"' in P.as_text(P.read_all(pc.home)[0][0])
    f, w, text = why(Pc(pc.home / "b"), [], T0, run=kernel([C.Row(T0 + 2960 + x, PROCESSOR, BOOT) for x in (0, 10, 20)]), code=1)
    assert w.cause == "error" and "screen" not in text


def ended(what, at, word="Stopped target", kind=STOPPED):
    return C.Row(T0 + at, f"{kind} {word} {what}", OLD)


DESKTOP, MENU = "graphical-session.target - Current graphical user session.", began("dbus-:1.2-org.kde.Shutdown@0.service.", 90)


@pytest.mark.parametrize("line", FLIPS.values(), ids=FLIPS)
def test_a_screen_that_stood_still_until_the_restart(pc, readable, line):
    """The picture stands still, the PC runs on, and the player restarts it. The driver has no line about a reset then."""
    assert frozen(pc, [0, 10, 20], 90, line) == [FROZE]
    text = P.as_text(P.read_all(pc.home)[0][0])
    assert "the graphics card stopped updating the screen, and the driver waited for it in vain. Soon after that" in text and "refresh rate" in text and "ray tracing" not in text and "stopped responding" not in text
    assert frozen(pc, [0, 10, 20], 90, line) == []             # once
    assert not C.begins(line) and C.stops_in(rows([line] * 9, step=10)) == []            # and nothing in the game: it's no stop of the card


@pytest.mark.parametrize("times,end,told", [
    ([0, 10, 20], 590, True), ([0, 10, 20], 610, False),           # several, and the PC was used for longer after that
    ([0], 170, False), ([0], 3600, False),                         # one alone
    ([0, 0.2, 0.4], 300, False),                                   # one moment, on three screens
    ([0, 45, 90], 300, False), ([0, 30, 60], 300, True),           # within about a minute
    ([0, 10, 20, *range(60, 7200, 30)], 7230, False)])             # a card that writes this all day, and works
def test_which_lines_about_the_screen_count(pc, readable, times, end, told):
    assert frozen(pc, times, end) == ([FROZE] if told else [])


@pytest.mark.parametrize("end,stopped,told", [(170, 170, True), (170, 168, True), (170, None, False), (170, -3600, False), (190, 190, False)])
def test_one_line_about_the_screen_counts_only_if_the_pc_was_not_shut_down(pc, monkeypatch, readable, end, stopped, told):
    """Before an ordinary restart (TGOS's own button, the login screen, a terminal) it's harmless. The three keys end the PC in the same way, for the journal too: they start /sbin/reboot, and that asks logind."""
    unclean(monkeypatch, *([T0 + stopped] if stopped else []))
    assert frozen(pc, [0], end) == ([FROZE] if told else [])


@pytest.mark.parametrize("units,told", [
    ([ended(DESKTOP, 80)], True),                                  # the three keys: the PC shuts down after the lines
    ([ended(DESKTOP, -5)], False), ([ended("graphical.target - Graphical Interface.", -5)], False), ([ended("plasma-kwin_wayland.service - KDE Wayland Compositor.", -1, "Stopping", STOPPING)], False),
    ([ended("plasma-login-kwin_wayland.service - KDE Window Manager", -100, "Stopping", STOPPING)], False),
    ([ended("plasma-login-kwin_wayland.service - KDE Window Manager", -30, "Stopping", STOPPING), began(DESKTOP, -28, word="Reached target")], True),       # the login screen goes when the desktop comes
    ([ended(DESKTOP, -3600)], True), ([ended("plasma-plasmashell.service - KDE Plasma Workspace.", -5)], True),
    ([MENU, ended(DESKTOP, 91)], False),                           # who restarts from the menu sees it
    ([began("dbus-:1.2-org.kde.Shutdown@0.service.", -5), ended(DESKTOP, 30)], False),               # the line came between the click and the end of the desktop
    ([began("dbus-:1.2-org.kde.Shutdown@0.service.", -100), ended(DESKTOP, -95), began(DESKTOP, -60, word="Reached target")], True),       # somebody logged out and in again
    ([began("app-org.kde.konsole-1.scope - Konsole", 60)], False), ([began("app-org.kde.konsole-1.scope - Konsole", -60)], True), ([began("dbus-:1.2-org.kde.LogoutPrompt@0.service.", 30)], True)])
@pytest.mark.parametrize("times", [[0], [0, 10, 20]])
def test_a_desktop_that_closes_or_goes_on_is_no_frozen_screen(pc, monkeypatch, readable, units, told, times):
    unclean(monkeypatch, *([T0 + 120] if times == [0] else []))        # one line alone counts only then
    assert frozen(pc, times, 120, units=sorted(units, key=lambda r: -r.at)) == ([FROZE] if told else [])


def test_a_stop_of_the_card_explains_its_screen(pc, readable):
    """Such lines after a stop belong to it, however long they go on, and another card's don't."""
    late = [T0 + 100 + 10 * i for i in range(5)]
    assert frozen(pc, [x - T0 for x in late], 200, more=[rows(DEAD, T0, OLD)]) == [BEFORE_RESTART]
    assert frozen(Pc(pc.home / "b"), [x - T0 for x in late], 200, more=[rows([NV + "31, pid=5000, name=game.exe, channel 0x1"], T0, OLD)]) == [FROZE]
    assert frozen(Pc(pc.home / "c"), [0, 10, 20], 60, boot=BOOT) == []                    # the desktop closed, and the PC runs on


def test_a_screen_that_was_told_after_the_game_is_told_once_more_after_the_restart(pc, readable):
    """As with a card that did not come back: if the picture stood still until the restart, nobody saw the first notice."""
    times = [0, 10, 20, 30]
    C.note(pc.home, C.signs_in([C.Row(T0 + t, FLIPS["amdgpu"], OLD) for t in times], [])[0], "game")
    assert [frozen(pc, times, 150) for _ in range(2)] == [[FROZE], []]


def test_what_was_told_at_a_login_ends_the_search_whatever_the_journal_says_later(pc, monkeypatch, readable):
    """What lies before it is no news any more: not when the journal is slow the next time, or when the list of reports was cleared."""
    before, run = rows(DEAD, T0 - 5000, "3" * 32), None
    run = kernel(before, [C.Row(T0 + 10 * i, FLIPS["amdgpu"], OLD) for i in range(4)], last={"3" * 32: T0 - 4900, OLD: T0 + 60})

    def slow(argv, **k):
        if L.UNIT_STOPPED in argv:
            raise subprocess.TimeoutExpired(argv, 20)
        return run(argv, **k)
    assert login(pc, run) == [FROZE] and login(pc, slow, now=T0 + 90000) == []
    unclean(monkeypatch, T0 + 100)
    both, b = kernel(rows([MAPPING], T0, OLD), [C.Row(T0 + 20 + 10 * i, FLIPS["NVIDIA"], OLD) for i in range(4)], last={OLD: T0 + 100}), Pc(pc.home / "b")
    assert login(b, both) == [DRIVER]
    unclean(monkeypatch)
    assert login(b, both, now=T0 + 90000) == []


def test_a_journal_without_an_answer_says_nothing_about_a_screen(pc, readable):
    def slow(kind, code=0):
        def wrap(run):
            def ask(argv, **k):
                if "_TRANSPORT=kernel" not in argv and (L.UNIT_STOPPED in argv) == kind and L.UNIT_STARTED in argv:
                    if code:
                        return types.SimpleNamespace(returncode=code, stdout="", stderr="")
                    raise subprocess.TimeoutExpired(argv, 20)
                return run(argv, **k)
            return ask
        return wrap
    assert [frozen(pc, [0, 10, 20], 90, run=slow(kind, code)) for kind in (True, False) for code in (0, 2)] == [[]] * 4


@pytest.mark.parametrize("line", FLIPS.values(), ids=FLIPS)
def test_a_game_that_was_closed_because_the_picture_stood_still(pc, readable, line):
    f, w, text = why(pc, [], T0, run=kernel([C.Row(T0 + 2950 + 10 * i, line, BOOT) for i in range(4)]), code=1)
    assert (w.cause, w.source, w.notify) == ("graphics", "likely", True) and w.title == '"Game X" closed after 50 minutes: the graphics card stopped updating the screen'
    assert w.summary == ("50 seconds before that, the card stopped updating the screen, and the driver waited for it in vain. That's most likely why the game closed. Start it again. "
                         "If the picture stands still once more, restart the PC.") and C.SCREEN in text and "stopped responding" not in text


@pytest.mark.parametrize("at,k,cause", [
    ([2990], dict(code=1), "error"), ([2970, 2980, 2990], dict(code=0), "normal"), ([2970, 2980, 2990], dict(code=137), "graphics"),       # Steam's Stop button
    ([2850, 2860, 2870], dict(code=1), "error"),                   # it went on for two more minutes
    ([2700 + 20 * i for i in range(15)], dict(code=1), "error"),   # and these had been coming all the time
    ([2990, 3005, 3015], dict(code=1), "error"),                   # the screen after the game's end
    ([70, 80, 90], dict(code=1, lasted=100), "error")])          # a game that never came up has other reasons
def test_when_a_screen_is_no_reason_for_a_games_end(pc, readable, at, k, cause):
    f, w, text = why(pc, [], T0, run=kernel([C.Row(T0 + x, FLIPS["amdgpu"], BOOT) for x in at]), **k)
    assert w.cause == cause and (cause == "graphics" or "updating the screen" not in text), (w.cause, text)


# --- NVIDIA's error with a card that is nearly full (GM-24, KI-563) -----------------------------------------------------------------------------------------------------

MAPPING = "NVRM: intermapRegisterDmaMapping: Failed to insert new mapping node for range 0x7F3400000-0x7F340FFFF!"
DRIVER = "The graphics driver had an error before the PC stopped"


def unclean(monkeypatch, *at, kind="unclean-end"):
    """The reports of tgos-crash-report."""
    monkeypatch.setattr(P, "read_folder", lambda folder, owner, by_root=False, real=P.read_folder: ([P.Problem("crash", P.make_id(kind, x), P.utc(x), "t", "s") for x in at], []) if folder == P.SYSTEM_DIR else real(folder, owner, by_root))


@pytest.mark.parametrize("end,stopped,told", [(90, [90], True), (90, [88], True), (90, [], False), (90, [-3600], False), (400, [400], False), (3600, [3600], False)])
def test_a_pc_that_stopped_right_after_nvidias_error(pc, monkeypatch, readable, end, stopped, told):
    """Only if the start of the PC ended without a shutdown: the line alone doesn't prove that anything froze."""
    unclean(monkeypatch, *(T0 + x for x in stopped))
    run = kernel(rows([MAPPING] * 15, T0, OLD, step=1.3), last={OLD: T0 + end})
    assert login(pc, run, now=T0 + end + 120) == ([DRIVER] if told else []) and login(pc, run, now=T0 + end + 240) == []
    if told:
        (p,) = [p for p in P.read_all(pc.home)[0] if p.kind == "graphics"]
        text = P.as_text(p)
        assert len(W._body(p)) <= 345 and len(p.title) <= 95 and "Turn down the texture quality" in p.summary and MAPPING in text and "stopped without being shut down" in text and "stopped responding" not in text


def test_nvidias_error_says_nothing_else(pc, monkeypatch, readable):
    unclean(monkeypatch, T0 + 60, kind="system-crash")         # that has a notice of its own
    assert login(pc, kernel(rows([MAPPING] * 5, T0, OLD), last={OLD: T0 + 60})) == []
    unclean(monkeypatch, T0 + 60)
    assert login(pc, kernel(rows([MAPPING] * 5, T0), last={})) == []                      # the desktop closed, and the PC runs on
    assert not C.begins(MAPPING) and C.stops_in(rows([MAPPING] * 9)) == [] and now_check(pc, monkeypatch, [MAPPING] * 9) == ([], [])       # and nothing while a game goes on
    full = AMD + "[drm] *ERROR* Not enough memory for command submission!"
    assert login(pc, kernel(rows([full] * 5, T0, OLD), last={OLD: T0 + 60})) == []


def test_nvidias_error_and_what_came_with_it(pc, monkeypatch, readable):
    unclean(monkeypatch, T0 + 100)
    flips = [C.Row(T0 + 20 + 10 * i, FLIPS["NVIDIA"], OLD) for i in range(4)]
    assert login(pc, kernel(rows([MAPPING], T0, OLD), flips, last={OLD: T0 + 100})) == [DRIVER]                                                      # it says why the picture stood still
    assert login(Pc(pc.home / "b"), kernel(rows([MAPPING], T0, OLD), rows(GONE[0], T0 + 20, OLD), last={OLD: T0 + 100})) == [BEFORE_RESTART]          # the card itself was gone
