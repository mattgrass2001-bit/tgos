#!/usr/bin/env python3
"""rtc-watch.py SOCKET LOG: what a VM's clock chip says, compared with the real time, and every time that the guest writes it. (VIRTUAL lab)

SOCKET is a second QMP socket of the VM (QEMU: -qmp unix:SOCKET,server=on,wait=off). QEMU sends the event RTC_CHANGE for each write of the guest to the chip; the chip's content is the
property "rtc-time" of the machine. A chip in UTC differs by +0:00:00 from the real time (UTC), one in Chicago's winter time by -6:00:00. Ends when the VM ends.
When the VM restarts and the file LOG.eject is there, the installer's medium is taken out, as a person takes out the stick."""
import datetime as dt
import json
import os
import socket
import sys
import time

path, out = sys.argv[1:]
s = socket.socket(socket.AF_UNIX)
for _ in range(100):
    try:
        s.connect(path)
        break
    except OSError:
        time.sleep(0.1)
f = s.makefile("rw")
events = []


def read(want):
    while True:
        line = f.readline()
        if not line:
            raise EOFError
        m = json.loads(line)
        if "event" in m:
            events.append(m)
        elif want in m:
            return m[want]


def cmd(name, **a):
    f.write(json.dumps({"execute": name, "arguments": a}) + "\n")
    f.flush()
    return read("return")


def signed(seconds):
    h, r = divmod(abs(round(seconds)), 3600)
    return f"{'-' if round(seconds) < 0 else '+'}{h}:{r // 60:02}:{r % 60:02}"


def chip():
    t = cmd("qom-get", path="/machine", property="rtc-time")
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    c = dt.datetime(t["tm_year"] + 1900, t["tm_mon"] + 1, t["tm_mday"], t["tm_hour"], t["tm_min"], t["tm_sec"])
    return c, (c - now).total_seconds() + 0.5


read("QMP")
cmd("qmp_capabilities")
last, shown = None, 0.0
with open(out, "a", buffering=1) as log:
    def say(text):
        c, off = chip()
        print(f"{dt.datetime.now(dt.timezone.utc):%F %T}Z  chip {c:%F %T} = real time {signed(off)}  {text}", file=log)
        return off
    try:
        last = say("start")
        while True:
            time.sleep(0.5)
            _, off = chip()
            writes = [e for e in events if e["event"] == "RTC_CHANGE"]
            if any(e["event"] == "RESET" for e in events):
                out_now = os.path.exists(out + ".eject")
                if out_now:
                    cmd("eject", device="cd0", force=True)
                    os.unlink(out + ".eject")
                say("the PC restarts" + ("; the installer's medium is taken out now" if out_now else ""))
            events.clear()
            if writes:
                last, shown = say(f"<- the guest wrote the chip ({len(writes)}x)"), time.time()
            elif abs(off - last) > 3 or time.time() - shown > 60:
                last, shown = say(""), time.time()
    except (EOFError, OSError):
        print(f"{dt.datetime.now(dt.timezone.utc):%F %T}Z  the VM has ended", file=log)
