"""Attacks on clock.ks's %pre and %post --nochroot. Prints one block per case; the decisive line is "chip:", the chip's wall time minus real UTC."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from clockrig import World, CLOCK_KS  # noqa: E402

TEXT = CLOCK_KS.read_text()
BASE = Path("attack/worlds")
H = 3600


def hm(s):
    sign = "-" if s < 0 else "+"
    s = abs(s)
    return f"{sign}{s // 3600}:{s % 3600 // 60:02d}"


def case(name, *, expect=None, before=None, after_pre=None, network=True, kernel_sync=True, posix=True, extra_opts=(), **kw):
    w = World(BASE / name, **kw)
    if before:
        before(w)
    w.pre(TEXT)
    if after_pre:
        after_pre(w)
    if network:
        (w.w / "chronyd").write_text("Normal")
        if kernel_sync:
            (w.w / "kernel-sync").touch()
    elif network is False:
        (w.w / "chronyd").write_text("Not synchronised")
    w.anaconda_hwclock()
    if (w.w / "kernel-sync").exists():                       # the kernel's 11-minute mode writes UTC over the chip
        w.chip_set_wall(0)
    res = w.post(TEXT, posix=posix, extra_opts=extra_opts)
    if (w.w / "kernel-sync").exists():
        w.chip_set_wall(0)
    print(f"=== {name}")
    for opts, r in res:
        print(f"  [{opts}] exit={r.returncode}")
        for line in (r.stdout + r.stderr).strip().splitlines():
            print("   |", line)
    got = w.chip_offset()
    print(f"  chip: {hm(got)}" + (f"   (expected {hm(expect)})" if expect is not None else "") + ("   <-- DIFFERENT" if expect is not None and got != expect else ""))
    print("  calls:", " ; ".join(l for l in (w.w / "log").read_text().splitlines()))
    return w


if __name__ == "__main__":
    CHI = World.zone_offset("America/Chicago")
    # A: the engineer's main case, for reference
    case("A-windows-network", expect=CHI, skew=0)
    # B: Windows keeps the chip on UTC (RealTimeIsUniversal), Anaconda still says LOCAL because it found Windows
    case("B-utc-chip-windows-network", chip_zone=None, skew=0, expect=CHI)
    case("C-utc-chip-windows-no-network", chip_zone=None, network=False, expect=0)
    # D: chronyd runs but is never in sync; the clock was not touched
    case("D-chronyd-never-in-sync", network=False, expect=CHI)
    # D2: chronyd stopped by the person (NTP off in the installer) after it had stepped the clock by 6 h
    case("D2-ntp-switched-off-after-step", network=None, after_pre=lambda w: w.set_skew(0), expect=CHI)
    # E: chronyd in sync, then Anaconda's hwclock --hctosys put the clock back to the chip's wall time taken for UTC, chronyd has not polled again yet
    case("E-hctosys-after-sync-window", network=True, kernel_sync=False, after_pre=lambda w: w.set_skew(w.offset), expect=CHI)
    # F: no RTC at /sys/class/rtc/rtc0
    w = case("F-no-rtc0", before=lambda w: [p.unlink() for p in (w.w / "rtc0").iterdir()] and None, skew=0)
    # G-H: missing programs
    case("G-no-hwclock", tools=("date", "chronyc", "systemctl"), skew=0)
    case("H-no-chronyc-no-systemctl", tools=("hwclock", "date"), skew=0, network=None)
    case("H2-chip-refuses", before=lambda w: (w.w / "chip-refuses").touch(), skew=0)
    # I: no /etc/adjtime in the new system; J: the new system's zone file is missing
    case("I-no-adjtime", mode=None, skew=0, expect=0)
    case("J-zone-file-missing", zone="Nowhere/Nothing", skew=0)
    # K: a medium younger than the chip's offset, Anaconda's clock floor late (uptime 1000 s at the floor), no network
    def late_floor(w):
        made = time.time() - 2 * H
        os.utime(w.w / "buildstamp", (1, made))
        # the floor set the clock to `made` when the PC had been on for 1000 s; now uptime is 1400 s
        w.set_skew(int(-2 * H + 400))
        (w.w / "uptime").write_text("1400.00 9.0\n")
    def early_floor(w):
        made = time.time() - 2 * H
        os.utime(w.w / "buildstamp", (1, made))
        w.set_skew(int(-2 * H + 1300))
        (w.w / "uptime").write_text("1400.00 9.0\n")
    case("K1-floor-early-no-network", network=False, after_pre=early_floor, uptime=100, expect=CHI)
    case("K2-floor-late-no-network", network=False, after_pre=late_floor, uptime=100, expect=CHI)
    # L: the time zone of the installer is not the one of Windows (Anaconda's default New York, PC in Chicago)
    case("L-installer-zone-differs", zone="America/New_York", skew=0, expect=CHI)
    # M: a zone east of UTC
    case("M-tokyo", zone="Asia/Tokyo", chip_zone="Asia/Tokyo", skew=0, expect=World.zone_offset("Asia/Tokyo"))
    # N: with set -e (not what Anaconda does), and with the chip refusing
    case("N-set-e-chip-refuses", before=lambda w: (w.w / "chip-refuses").touch(), skew=0, extra_opts=("-e",))
    # O: date -s refused
    case("O-date-s-fails", before=lambda w: (w.w / "date-s-fails").touch(), skew=0, expect=CHI)
    case("O2-date-s-fails-kernel-mode", before=lambda w: (w.w / "date-s-fails").touch(), skew=0, expect=CHI)
