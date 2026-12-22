#!/usr/bin/env python3
"""Do the tests of bench/vramfull.py notice faults? Plants one fault at a time in a copy of the code and runs bench/tests/test_vramfull.py on it (E-442).

    python3 evidence/fixes/vram-full/mutate.py [name ...]        from the repository's root; about six minutes on four processors

v, k and w01 to w06 are the faults that the independent reviewer planted in the first version, where 28 of 33 were not noticed. n are faults in what was written after it, n19 to n25 after the second review.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V, K, W = "bench/vramfull.py", "bench/tgosbench/vkload.py", "bench/tgosbench/wlframes.py"
FAULTS = [
    ("v01 arms swapped", V, 'pc.capacity if arm == "B" else 0', 'pc.capacity if arm == "A" else 0'),
    ("v02 0 put back instead of the old value", V, "        put_back(pc, before, guard)\n", "        put_back(pc, 0, guard)\n"),
    ("v03 signals not handled", V, "            signal.signal(s, ask_to_stop)", "            pass"),
    ("v04 load not favoured", V, "            pc.set_low(group, pc.capacity) ", "            pass "),
    ("v05 load in session.slice", V, '"--slice=app.slice"', '"--slice=session.slice"'),
    ("v06 no memory limit on the programs", V, '"-p", f"MemoryMax={PROGRAM_CAP}",', ""),
    ("v07 no kill for a program that stays", V, "                c.kill()\n", ""),
    ("v08 standstill limit 150 s", V, "STILL_LIMIT = 15.0 ", "STILL_LIMIT = 150.0 "),
    ("v09 a load that never ends is waited for", V, "elif now - start > seconds + TOO_LONG:", "elif False:"),
    ("v10 no check that the setting can be written", V, 'elif not os.access(self.session / "dmem.low", os.W_OK):', "elif False:"),
    ("v11 columns A and B swapped", V, 'for x in "AB")', 'for x in "BA")'),
    ("v12 stopped turns not named", V, '        if r["stopped"]:\n            notes', "        if False:\n            notes"),
    ("v13 'never full' only below 50 %", V, 'if r["vram_top_share"] < 0.95:', 'if r["vram_top_share"] < 0.50:'),
    ("v14 KWin's least memory is the most", V, "min(kwin) >> 20", "max(kwin) >> 20"),
    ("v15 wrong words for the end of Xwayland", V, '"The X11 connection broke"', '"X11 connection lost"'),
    ("v16 free memory limit 4000 MiB", V, "if free < 8192:", "if free < 4000:"),
    ("v17 journal read for no time at all", V, "count_messages(began, time.time())", "count_messages(began, began)"),
    ("v18 the run goes on without Xwayland", V, '            if r["xwayland_ended"]:', "            if False:"),
    ("v19 card use limit 95 %", V, "total * 0.35", "total * 0.95"),
    ("v20 the window's end not noticed", V, "elif children[0].poll() is not None:", "elif False:"),
    ("k01 no end by itself", K, "    signal.alarm(int(a.seconds) + 40)", "    pass  #"),
    ("k02 any card", K, "if f[0] == want), None)", "if True), None)"),
    ("k03 only the first block written", K, "self.blocks[(n * touch + k) % len(self.blocks)]", "self.blocks[0]"),
    ("k04 always the first fence", K, "        i = n % AHEAD\n", "        i = 0\n"),
    ("k05 memory freed while in use", K, "                card.idle()\n                card.give_back(0)", "                card.give_back(0)"),
    ("k06 full only at the end", K, "(seconds / 3)))", "(seconds)))"),
    ("k07 memory given back is not taken again", K, "                card.give_back(0)\n                card.take()\n", "                card.give_back(0)\n"),
    ("w01 dropped pictures count as shown", W, "                self.dropped += 1\n", "                self.dropped += 1\n                self.shown.append(time.monotonic())\n"),
    ("w02 clock difference left in", W, "{t - ahead:.6f}", "{t:.6f}"),
    ("w03 wrong answer to configure", W, "message(self.xdg, 4, struct", "message(self.xdg, 3, struct"),
    ("w04 no answer to a ping", W, '            self.send(message(self.wm, 3, struct.unpack("=I", body)[0]))', "            pass"),
    ("w05 closed window ignored", W, "and not w.closed:", "and True:"),
    ("w06 draws before it is asked", W, "if w.ready and w.frame is None and w.free:", "if w.ready and w.free:"),
    ("n01 the guard does nothing", V, 'open(path, "w").write(old)', "0"),
    ("n02 a signal cuts the step", V, "    Asked.stop = True\n", "    raise KeyboardInterrupt\n"),
    ("n03 the wish to stop is ignored in a turn", V, "                if Asked.stop:\n                    break\n                elif", "                if"),
    ("n04 the run goes on after the wish to stop", V, "            if Asked.stop:\n                break\n", ""),
    ("n05 a setting that stays is not said", V, "    if not pc.low_is(pc.session, before):\n        raise CannotRun(f\"the old", "    if False:\n        raise CannotRun(f\"the old"),
    ("n06 the memory limit is not read back", V, 'return number(group / "memory.max") == PROGRAM_CAP', "return True"),
    ("n07 swap allowed", V, '"-p", "MemorySwapMax=0", ', ""),
    ("n08 no limit for what leaves the card", V, "elif used + (over_mib << 20) > OFF_CARD:", "elif False:"),
    ("n09 a game that starts later is not seen", V, "if n and (p := pc.problems(over_mib)):", "if False:"),
    ("n10 failed turns are compared", V, '(r["load_ended_well"] and not r["stopped"] or', '(True or'),
    ("n11 a failed load is not named", V, '        elif not r["load_ended_well"]:', "        elif False:"),
    ("n12 the end of Xwayland is not in the report", V, '        if r["xwayland_ended"]:\n            notes', "        if False:\n            notes"),
    ("n13 no word that the fault did not happen", V, "elif refused and not any(refused):", "elif False:"),
    ("n14 one submission per frame", K, "SUBMITS = 16 ", "SUBMITS = 1  "),
    ("n15 the fence on the first part", K, "if part == SUBMITS - 1 else", "if part == 0 else"),
    ("n16 the log only at the end", K, "buffering=1", "buffering=1 << 20"),
    ("n17 the screen may lock", W, "        if awake: ", "        if False: "),
    ("n19 the guard dies with the shell", V, "os.setsid()\n", ""),
    ("n20 fills the card behind a locked screen", V, "if not comes_true(lambda: read_shown(shown)[0]):", "if False:"),
    ("n21 a game that starts in a turn is not seen", V, "elif len(samples) % 8 == 0 and pc.wine():", "elif False:"),
    ("n22 goes on after KWin's end", V, 'if r["stopped"] and not r["stood_still"]:', "if False:"),
    ("n23 a leftover is taken for the old setting", V, "    if pc.low_is(pc.session, pc.capacity):", "    if False:"),
    ("n24 an unreadable journal counts as no message", V, "    if None in refused:", "    if False:"),
    ("n25 success although no turn counts", V, "if any(counts(r, \"still_s\") for _, r in results(out)) else 1", ""),
    ("n18 Wine's long name not cut", V, "{name[:15] for name", "{name for name"),
]
ROOT = Path.cwd()


def run(folder: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "bench/tests/test_vramfull.py"], cwd=folder,
                          env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, timeout=300)


def one(base: Path, fault) -> str:
    name, file, old, new = fault
    folder = base / name.split()[0]
    for p in ("bench", "evidence/fixes/vram-full"):
        shutil.copytree(ROOT / p, folder / p, ignore=shutil.ignore_patterns("__pycache__"))
    text = (folder / file).read_text()
    if text.count(old) != 1:
        return f"NOT PLANTED ({text.count(old)} places) {name}"
    (folder / file).write_text(text.replace(old, new))
    r = run(folder)
    seen = [x.split("::")[1].split(" ")[0] for x in r.stdout.splitlines() if x.startswith("FAILED")]
    return f"{'noticed    ' if r.returncode == 1 else 'NOT NOTICED' if r.returncode == 0 else f'ERROR {r.returncode}'} {name}: {', '.join(seen)}"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        clean = one(Path(t), ("clean copy", V, "class CannotRun", "class CannotRun"))
        if not clean.startswith("NOT NOTICED"):
            sys.exit("the tests fail without any fault: " + clean)
        with ThreadPoolExecutor(int(os.environ.get("JOBS", "6"))) as ex:
            lines = list(ex.map(lambda f: one(Path(t), f), [f for f in FAULTS if not sys.argv[1:] or f[0].split()[0] in sys.argv[1:]]))
    print("\n".join(lines))
    print(f"{sum(x.startswith('noticed') for x in lines)} of {len(lines)} noticed; the unchanged copy passes")
