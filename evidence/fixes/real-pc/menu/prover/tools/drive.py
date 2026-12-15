"""Run grub-emu in a pseudo terminal and press keys on cue. usage: drive.py <grubdir> <script.json> <transcript>
script: list of steps {"wait": "text" (regex on the screen text since the last step) | "after": seconds, "send": "keys", "delay": s}
The run ends when grub-emu exits or after "limit" seconds (last element {"limit": n})."""
import json, os, pty, re, select, sys, time
grubdir, steps, out = sys.argv[1], json.load(open(sys.argv[2])), sys.argv[3]
limit = next((s["limit"] for s in steps if "limit" in s), 60)
steps = [s for s in steps if "limit" not in s]
pid, fd = pty.fork()
if pid == 0:
    os.environ.update(TERM="vt100", ESCDELAY="25", LINES="25", COLUMNS="80")
    os.execvp("grub-emu", ["grub-emu", "-d", grubdir])
t0 = time.time(); buf = b""; log = open(out, "w"); seen_from = 0
def note(kind, data):
    log.write(f"{time.time()-t0:7.2f} {kind} {data!r}\n"); log.flush()
step = 0; step_t = t0
while time.time() - t0 < limit:
    r, _, _ = select.select([fd], [], [], 0.05)
    if r:
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        buf += data; note("out", data.decode("latin-1"))
    if step < len(steps):
        s = steps[step]
        text = re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b" ", buf[seen_from:]).decode("latin-1")
        ready = ("wait" in s and re.search(s["wait"], text)) or ("after" in s and time.time() - step_t >= s["after"])
        if ready and "due" not in s:
            s["due"] = time.time() + s.get("delay", 0)
        if "due" in s and time.time() >= s["due"]:
            for ch in s.get("send", ""):
                os.write(fd, ch.encode("latin-1")); note("key", ch); time.sleep(s.get("gap", 0.05))
            step += 1; step_t = time.time(); seen_from = len(buf)
    pid_done, _ = os.waitpid(pid, os.WNOHANG)
    if pid_done:
        note("exit", "grub-emu exited"); break
else:
    note("limit", "time limit; killing"); os.kill(pid, 9)
