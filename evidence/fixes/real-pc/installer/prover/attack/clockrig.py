"""Prover's own rig for image/installer/clock.ks (not the engineer's stand-ins).

The world: a real time T (the test's clock), the installer's system clock = T + skew, a clock chip that holds a wall-clock
string, the kernel's 11-minute mode, chronyd. Every program that would touch the PC is a stand-in; the rest are the real
coreutils/grep/sed. The %pre and %post scripts are taken from clock.ks as they are and run with bash --posix (Fedora's /bin/sh).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

CLOCK_KS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("new/image/installer/clock.ks")


def sections(text, head):
    return [(m[1].strip(), m[2]) for m in re.finditer(rf"(?ms)^%{head}\b(?!-)([^\n]*)\n(.*?)^%end$", text)]


HWCLOCK = r'''#!/usr/bin/bash
# stand-in: --systohc writes the system clock into the chip, in the time zone of $TZ when --localtime, in UTC when --utc
echo "hwclock TZ=${TZ-unset} $*" >>"$W/log"
[[ -e "$W/no-hwclock" ]] && { echo "hwclock: Cannot access the Hardware Clock via any known method." >&2; exit 1; }
[[ -e "$W/chip-refuses" ]] && { echo "hwclock: ioctl(RTC_SET_TIME) to /dev/rtc0 to set the time failed: Invalid argument" >&2; exit 1; }
now=$(( $(/usr/bin/date -u +%s) + $(/usr/bin/cat "$W/skew") ))
if [[ " $* " == *" --utc "* ]]; then z=UTC0; else z=${TZ:-UTC0}; fi
TZ=$z /usr/bin/date -d "@$now" '+%F' >"$W/rtc0/date"; TZ=$z /usr/bin/date -d "@$now" '+%T' >"$W/rtc0/time"
'''
DATE = r'''#!/usr/bin/bash
# stand-in: the installer's clock = real time + skew; date -s moves the skew and ends the kernel's 11-minute mode
skew=$(/usr/bin/cat "$W/skew")
now=$(( $(/usr/bin/date -u +%s) + skew ))
if [[ "$1" == -s ]]; then
  echo "date $*" >>"$W/log"; [[ -e "$W/date-s-fails" ]] && { echo "date: cannot set date: Operation not permitted" >&2; exit 1; }
  to=${2#@}; to=${to%.*}; echo $(( to - $(/usr/bin/date -u +%s) )) >"$W/skew"; /usr/bin/rm -f "$W/kernel-sync"; exit 0
fi
for a in "$@"; do case "$a" in -d|-r|--date*|--reference*) exec /usr/bin/date "$@";; esac; done
exec /usr/bin/date -d "@$now" "$@"
'''
CHRONYC = r'''#!/usr/bin/bash
[[ -e "$W/chronyd" ]] || { echo "506 Cannot talk to daemon"; exit 1; }
printf 'Reference ID    : C0A80001 (192.168.0.1)\nStratum         : 3\nRef time (UTC)  : Thu Dec 10 08:00:00 2026\nSystem time     : 0.000001 seconds slow of NTP time\nLeap status     : %s\n' "$(/usr/bin/cat "$W/chronyd")"
'''
SYSTEMCTL = r'''#!/usr/bin/bash
echo "systemctl $*" >>"$W/log"
[[ "$*" == "stop chronyd" ]] && /usr/bin/rm -f "$W/chronyd"
exit 0
'''
REAL = ("cat", "cut", "grep", "readlink", "sed", "echo")


class World:
    def __init__(self, root: Path, *, mode="LOCAL", zone="America/Chicago", chip_zone="America/Chicago", skew=None, uptime=400, medium_age=30 * 86400,
                 tools=("hwclock", "date", "chronyc", "systemctl")):
        self.w = root
        shutil.rmtree(root, ignore_errors=True)
        for d in ("bin", "rtc0", "sysroot/etc", "sysroot/root", "etc", "run"):
            (root / d).mkdir(parents=True)
        stand = {"hwclock": HWCLOCK, "date": DATE, "chronyc": CHRONYC, "systemctl": SYSTEMCTL}
        for name in tools:
            (root / "bin" / name).write_text(stand[name])
            (root / "bin" / name).chmod(0o755)
        for name in REAL:
            p = shutil.which(name)
            if p:
                (root / "bin" / name).symlink_to(p)
        (root / "sysroot/usr").symlink_to("/usr")
        if zone:
            (root / "sysroot/etc/localtime").symlink_to(f"../usr/share/zoneinfo/{zone}")
        if mode:
            (root / "sysroot/etc/adjtime").write_text(f"0.0 0 0.0\n0\n{mode}\n")
        self.offset = self.zone_offset(chip_zone) if chip_zone else 0
        # the kernel read the chip at its start: the installer's clock is the chip's wall time taken for UTC
        (root / "skew").write_text(f"{self.offset if skew is None else skew}\n")
        self.chip_set_wall(self.offset)
        (root / "uptime").write_text(f"{uptime}.40 999.0\n")
        (root / "buildstamp").write_text("[Main]\n")
        os.utime(root / "buildstamp", (1, time.time() - medium_age))
        (root / "etc/chrony.conf").write_text("pool 2.fedora.pool.ntp.org iburst\ndriftfile /var/lib/chrony/drift\nmakestep 1.0 3\nrtcsync\n")
        (root / "log").write_text("")

    @staticmethod
    def zone_offset(zone: str) -> int:
        out = subprocess.run(["date", "+%z"], capture_output=True, text=True, env={"TZ": zone}).stdout.strip()
        sign = -1 if out[0] == "-" else 1
        return sign * (int(out[1:3]) * 3600 + int(out[3:5]) * 60)

    def chip_set_wall(self, offset: int):
        t = int(time.time()) + offset
        (self.w / "rtc0/date").write_text(time.strftime("%Y-%m-%d", time.gmtime(t)) + "\n")
        (self.w / "rtc0/time").write_text(time.strftime("%H:%M:%S", time.gmtime(t)) + "\n")

    def chip_offset(self) -> int:
        """chip wall time minus real UTC, rounded to minutes (seconds)."""
        s = (self.w / "rtc0/date").read_text().strip() + " " + (self.w / "rtc0/time").read_text().strip()
        t = int(subprocess.run(["date", "-u", "-d", s, "+%s"], capture_output=True, text=True, check=True).stdout)
        return round((t - time.time()) / 60) * 60

    def set_skew(self, s: int):
        (self.w / "skew").write_text(f"{s}\n")

    def run(self, script: str, posix=True, extra_opts=()):
        for old, new in (("/mnt/sysroot", "/sysroot"), ("/sys/class/rtc", ""), ("/run/tgos-clock-at-start", "/run/clock-at-start"),
                         ("/etc/chrony.conf", "/etc/chrony.conf"), ("/.buildstamp", "/buildstamp"), ("/proc/uptime", "/uptime")):
            script = script.replace(old, f"{self.w}{new}")
        args = [shutil.which("bash")] + (["--posix"] if posix else []) + list(extra_opts) + ["-c", script]
        return subprocess.run(args, capture_output=True, text=True, env={"PATH": f"{self.w}/bin", "W": str(self.w)}, timeout=60)

    def pre(self, text):
        for _, s in sections(text, "pre"):
            r = self.run(s)
            assert r.returncode == 0, r

    def anaconda_hwclock(self):
        """Anaconda's ConfigureHardwareClockTask: hwclock --systohc --local|--utc, with no time zone in its environment."""
        local = (self.w / "sysroot/etc/adjtime").exists() and (self.w / "sysroot/etc/adjtime").read_text().endswith("LOCAL\n")
        env_script = "unset TZ; hwclock --systohc " + ("--local" if local else "--utc")
        self.run(env_script)

    def post(self, text, **kw):
        out = []
        for opts, s in sections(text, "post"):
            if "--nochroot" in opts:
                r = self.run(s, **kw)
                out.append((opts, r))
        return out
