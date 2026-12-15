"""Second round: the rig's passage of time made right for the floor cases, a PC without an RTC, and a PC without Windows whose chip was on local time."""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from clock_attacks import case, World, H  # noqa: E402

CHI = World.zone_offset("America/Chicago")

def passed(seconds):
    """The %pre ran `seconds` before the %post: its record of the start must be that much older than the rig wrote."""
    def f(w):
        p = w.w / "run/clock-at-start"
        p.write_text(f"{int(p.read_text()) - seconds}\n")
    return f

def floor_at(uptime_at_floor, uptime_now=1400, age=2 * H):
    def f(w):
        passed(uptime_now - 100)(w)
        made = time.time() - age
        os.utime(w.w / "buildstamp", (1, made))
        w.set_skew(int(-age + (uptime_now - uptime_at_floor)))
        (w.w / "uptime").write_text(f"{uptime_now}.00 9.0\n")
    return f

case("K1-floor-at-60s-no-network", network=False, after_pre=floor_at(60), uptime=100, expect=CHI)
case("K2-floor-at-1000s-no-network", network=False, after_pre=floor_at(1000), uptime=100, expect=CHI)
case("K3-floor-at-60s-network", network=True, kernel_sync=False, after_pre=lambda w: (floor_at(60)(w), w.set_skew(0)), uptime=100, expect=CHI)
def no_rtc(w):
    for p in (w.w / "rtc0").iterdir():
        p.unlink()
    (w.w / "rtc0").rmdir()
    (w.w / "no-hwclock").touch()
case("F2-no-rtc-at-all", before=None, after_pre=no_rtc, skew=0)
case("P-no-windows-chip-was-local-network", mode="UTC", skew=0, expect=0)
case("P2-no-windows-chip-was-local-no-network", mode="UTC", network=False, expect=CHI)
