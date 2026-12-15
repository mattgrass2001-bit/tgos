"""A stand-in for a game, used by bench/tests/test_gameperf.py. It writes a MangoHud-style log into the folder that
MANGOHUD_CONFIG names, as MangoHud would, and then behaves as FAKE_MODE says. Frame times come from the environment:
FAKE_FRAME_MS (mean), FAKE_FRAMES, FAKE_COLD_HITCHES (extra 80 ms frames when the shader cache directory is empty),
FAKE_STEP_MS (a sampled log: the rows are that far apart whatever the frame time says), FAKE_SEED (the same frames every run).
FAKE_MODE: log-then-sleep (default), log-then-exit, log-then-exit-late, launcher-first (ends at once, its child logs 1.5 s later), launcher-exits (the process that was started ends but leaves a child in
its group; FAKE_CHILD_IGNORE_TERM=1 makes the child ignore SIGTERM), ignore-term, no-log, never."""
import os
import random
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

mode = os.environ.get("FAKE_MODE", "log-then-sleep")
if mode == "no-log":
    print("the game crashed on purpose; HOME is", os.environ.get("HOME"), flush=True)
    sys.exit(3)
if mode == "never":
    time.sleep(600)
if mode == "launcher-first":              # a launcher script: starts the game and ends at once; the game logs a moment later
    child = subprocess.Popen([sys.executable, __file__], env={**os.environ, "FAKE_MODE": "log-then-sleep", "FAKE_DELAY": "1.5"})
    if "FAKE_PIDFILE" in os.environ:
        Path(os.environ["FAKE_PIDFILE"]).write_text(f"{os.getpid()} {child.pid}\n")
    sys.exit(0)
time.sleep(float(os.environ.get("FAKE_DELAY", "0")))
conf = os.environ["MANGOHUD_CONFIG"]
out = Path(re.search(r"output_folder=([^,]+)", conf).group(1))
rng = random.Random(int(os.environ["FAKE_SEED"]) if "FAKE_SEED" in os.environ else os.getpid() * 7919 + time.time_ns())
mean = float(os.environ.get("FAKE_FRAME_MS", "8.0"))
n = int(os.environ.get("FAKE_FRAMES", "1500"))
ft = [max(0.5, rng.gauss(mean, mean * 0.02)) for _ in range(n)]
cache = Path(os.environ["MESA_SHADER_CACHE_DIR"]) if "MESA_SHADER_CACHE_DIR" in os.environ else None
if cache is not None:
    marker = cache / "shader.bin"
    if not marker.exists():                       # cold: compile (write the cache) and hitch while doing it
        marker.write_bytes(b"x" * 4096)
        for k in range(int(os.environ.get("FAKE_COLD_HITCHES", "0"))):
            ft[100 + k * 120] = 80.0
head = "fps,frametime,cpu_load,gpu_load,cpu_temp,gpu_temp,gpu_core_clock,gpu_mem_clock,gpu_vram_used,gpu_power,ram_used,elapsed"
lines = ["os,cpu,gpu,ram,kernel,driver,cpuscheduler", "Fake OS 1,Fake CPU,Fake GPU,1,6.0,fake,", head]
t_ns = 100_000_000
step = float(os.environ["FAKE_STEP_MS"]) if "FAKE_STEP_MS" in os.environ else None
for x in ft:
    t_ns += int((step or x) * 1e6)
    lines.append(f"{1000 / x:.2f},{x:.6f},50,60,0,0,0,0,0,0,0.1,{t_ns}")
(out / "fake_2026-01-01_00-00-00.csv").write_text("\n".join(lines) + "\n")
(out / "fake_2026-01-01_00-00-00_summary.csv").write_text("0.1% Min FPS,1% Min FPS\n1,1\n")
print("HOME is", os.environ.get("HOME"), flush=True)
if "FAKE_ORDERFILE" in os.environ:
    with open(os.environ["FAKE_ORDERFILE"], "a") as f:
        f.write(os.environ.get("FAKE_ID", "?"))
if mode == "ignore-term":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)       # inherited by the child below: only SIGKILL stops either
if "FAKE_PIDFILE" in os.environ and mode not in ("launcher-exits",) and "FAKE_DELAY" not in os.environ:
    child = subprocess.Popen(["sleep", "300"])
    Path(os.environ["FAKE_PIDFILE"]).write_text(f"{os.getpid()} {child.pid}\n")
if mode == "log-then-exit":
    sys.exit(0)
if mode == "log-then-exit-late":          # a game that closes itself a moment after its log is complete
    time.sleep(float(os.environ.get("FAKE_EXIT_AFTER", "1")))
    sys.exit(0)
if mode == "launcher-exits":
    ignore = (lambda: signal.signal(signal.SIGTERM, signal.SIG_IGN)) if os.environ.get("FAKE_CHILD_IGNORE_TERM") else None
    child = subprocess.Popen(["sleep", "300"], preexec_fn=ignore)
    if "FAKE_PIDFILE" in os.environ:
        Path(os.environ["FAKE_PIDFILE"]).write_text(f"{os.getpid()} {child.pid}\n")
    sys.exit(0)
time.sleep(600)
