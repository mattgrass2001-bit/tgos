#!/usr/bin/env python3
"""Days without a restart (edge case 5.13 and the criterion of seven days, docs/release-criteria-0.9.md), on machines that last a few hours each. LAB ONLY.

  lab/long-run.py part KEPT HOURS ALL_HOURS [--every MINUTES]

GitHub ends a job after six hours. So the VM (tgos-dev) stands still at the end of a part, its memory goes into a file, and the next part goes on with it on another
machine. The VM's system does not see it: its own clock stands still too, and it is not a sleep. Only hours in which it runs are counted. The PC's time of day is then
late by the pause and is set right, as a hypervisor's agent does it.

The first part (KEPT/state.json is not there) begins with the snapshot `installed` that lab/github/run.sh pc makes; a later one needs the folder $LAB_ROOT and the disk under
the VM's as the last one left them (lab/github/run.sh carries them). In the part in which ALL_HOURS are full, the PC gets an ordinary restart, and the result is written.
Exit: 0 with KEPT/state.json there is more to do, without it the run is over and well; 1 the run is over, and a check failed; 2 this machine could not begin or go on: another one
takes the state that the last part kept, unless a check has failed in this one. A PC that stops answering is no such case: that ends the run. One that does not answer after its memory
came back is: nobody can tell there whether the PC or the move to this machine is the reason.

Output: evidence/edge-cases-1.0/vm/days-without-a-restart.txt, ending in RESULT: PASS or FAIL.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("edge_cases", REPO / "lab/edge-cases.py")
edge = importlib.util.module_from_spec(spec)
sys.modules["edge_cases"] = edge
spec.loader.exec_module(edge)
NAME = "days-without-a-restart"
# What each of GitHub's machines with an AMD processor can give. A VM cannot go on where something that it uses is missing, nor on another maker's processor.
CPU = "EPYC-Rome-v2"
CPUINFO = Path("/proc/cpuinfo")


def until(v: edge.Edge, command: str, field: str, wanted: str, limit: float = 1200) -> None:
    end = time.time() + limit
    while (now := v.qmp(command)["return"].get(field)) != wanted:
        if now == "failed" or time.time() > end:
            raise edge.Failed(f"{command}: {field} is {now}, not {wanted}")
        time.sleep(1)


def stand_still(v: edge.Edge, file: Path) -> None:
    v.qmp("stop")
    v.qmp("migrate-set-parameters", **{"max-bandwidth": 1 << 40})
    v.qmp("migrate", uri=f"exec:zstd -q -f -T0 -o {file}")
    until(v, "query-migrate", "status", "completed")
    v.cut()


def go_on(v: edge.Edge, file: Path) -> None:
    v.start("-incoming defer", wait=False)
    v.qmp("migrate-incoming", uri=f"exec:zstd -q -dc {file}")
    until(v, "query-migrate", "status", "completed")
    until(v, "query-status", "status", "paused")
    v.qmp("cont")
    v.up()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=["part"])
    ap.add_argument("kept", type=Path)
    ap.add_argument("hours", type=float)
    ap.add_argument("all_hours", type=float)
    ap.add_argument("--every", type=float, default=60, help="minutes from one look to the next (60; less is for a trial of this program)")
    a = ap.parse_args(argv)
    state_file, memory = a.kept / "state.json", a.kept / "memory.zst"
    a.kept.mkdir(parents=True, exist_ok=True)
    maker = next((x.split(":")[1].strip() for x in CPUINFO.read_text().split("\n") if x.startswith("vendor_id")), "")
    if maker != "AuthenticAMD":
        print(f"this machine's processor is {maker}: the VM's kind of processor ({CPU}) needs an AMD")
        return 2
    os.environ["LAB_CPU"] = CPU
    end = time.time() + a.hours * 3600
    r, failed_before = edge.Report(edge.OUT / f"{NAME}.txt"), 0
    if state_file.exists():
        state = json.loads(state_file.read_text())
        state_file.unlink()                                # from here on the disk is newer than the memory that was kept
        r.file.write(state["said"])
        r.file.flush()
        r.good, r.bad = state["good"], state["bad"]
        failed_before = r.bad
        v = edge.Edge(r, state["images"], 0, a.all_hours, random.Random(0))
        go_on(v, memory)
        state["parts"] += 1
        late = time.time() - float(v.out("date +%s") or 0)
        v.out("sudo chronyc makestep")
        r.say(f"--- part {state['parts']}: the VM stood still for {late / 60:.0f} minutes and runs on another machine")
        r.check(v.out(edge.BOOT_ID) == state["since"]["boot"], "it is the same start")
    else:
        head = edge.run("git", "-C", REPO, "rev-parse", "HEAD").stdout.strip()
        r.say(f"{NAME}: cases 5.13. VIRTUAL, in parts (lab/long-run.py). {time.strftime('%F %TZ', time.gmtime())}, {head}")
        v = edge.Edge(r, {}, 0, a.all_hours, random.Random(0))
        edge.as_installed(v, "installed")
        v.start()
        r.say(v.image())
        state = {"parts": 1, "images": v.images, "since": edge.the_desktop_stays_open(v)}
    looks = round(a.all_hours * 60 / a.every)
    while state["since"]["hours"] < looks and time.time() + a.every * 60 < end and v.running():
        time.sleep(a.every * 60)
        edge.hour_without_a_restart(v, state["since"])
    if not v.running():
        r.check(False, "the PC still runs\n--- its console:\n" + v.console())
    elif state["since"]["hours"] < looks:
        try:
            stand_still(v, memory)
            state |= {"said": (edge.OUT / f"{NAME}.txt").read_text(), "good": r.good, "bad": r.bad}
            state_file.write_text(json.dumps(state, indent=1))
            print(f"kept for the next part: {memory.stat().st_size >> 20} MB of memory")
            return 0
        except (edge.Failed, subprocess.SubprocessError, OSError) as exc:
            if r.bad == failed_before:                     # what failed in an earlier part stands in the state that another machine takes
                raise
            for file in (state_file, memory):              # the run ends here: another machine would begin before the check that failed. The next words need the room of the memory.
                file.unlink(missing_ok=True)
            r.say(f"--- the state could not be kept: {exc}")
    else:
        try:
            edge.after_the_days(v)
            v.off()
        except edge.Failed as exc:
            r.check(False, f"the restart after it: {exc}\n--- the console:\n{v.console()}")
    r.say(f"RESULT: {'FAIL' if r.bad or not r.good else 'PASS'} ({r.good} checks passed, {r.bad} failed)")
    return 1 if r.bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (edge.Failed, subprocess.SubprocessError, OSError) as exc:
        print(f"this part ended early: {exc}")
        sys.exit(2)
