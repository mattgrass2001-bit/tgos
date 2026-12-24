"""What systemd does with tgos-devices-while-locked.service when the kernel ends one of its helpers for want of memory (E-608; D-371, point 5). The base's own kernel and systemd in QEMU, about two minutes, without KVM too.

    python3 -I evidence/fixes/locked-pc-moments/small-vm/out_of_memory.py UNPACKED-BASE        (unpacked by tools/unpack-base.py)

The unit and the program are TGOS's own. A drop-in limits the unit to 100 MB, and the stand-in for `loginctl` takes 300 MB when the test wants it. Tried with `OOMPolicy=stop`, systemd's default, and with the unit as it is.
The VM is the one of evidence/fixes/network-services-sandbox/small-vm/run.py, with a USB controller."""
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

GUEST = r'''
import subprocess, time
from pathlib import Path
UNIT, SWITCH = "tgos-devices-while-locked.service", Path("/sys/bus/usb/devices/usb1/interface_authorized_default")
run = lambda *a: subprocess.run(a, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout.strip()
stands, bad = Path("/run/stands"), 0
stands.mkdir()
(stands / "loginctl").write_text("""#!/usr/bin/bash
if [[ -e /run/tgos-devices/eat ]]; then rm /run/tgos-devices/eat; exec /usr/bin/python3 -I -c 'x = b"1" * 300_000_000'; fi
[[ $1 == show-seat ]] && { echo 2; exit; }
printf 'Class=user\\nState=active\\nLockedHint=%s\\nUser=1000\\n' "$([[ -e /run/locked ]] && echo yes || echo no)"
""")
(stands / "gdbus").write_text("#!/usr/bin/bash\nwhile :; do echo news; sleep 1; done\n")
for f in stands.iterdir():
    f.chmod(0o755)
drop = Path(f"/run/systemd/system/{UNIT}.d/lab.conf")
drop.parent.mkdir(parents=True)

def until(value, seconds=60):
    end = time.monotonic() + seconds
    while SWITCH.read_text().strip() != value and time.monotonic() < end:
        time.sleep(0.1)
    return SWITCH.read_text().strip() == value

print("kernel", run("uname", "-r"), "|", run("systemctl", "--version").splitlines()[0], flush=True)
for words, stays in ("OOMPolicy=stop", False), ("", True):
    run("systemctl", "stop", UNIT)
    drop.write_text(f"[Service]\nEnvironment=PATH=/run/stands:/usr/bin:/usr/sbin\nMemoryMax=100M\nMemorySwapMax=0\n{words}\n")
    run("systemctl", "daemon-reload")
    Path("/run/locked").unlink(missing_ok=True)
    run("systemctl", "start", UNIT)
    time.sleep(8)
    Path("/run/locked").touch()
    closed, pid = until("0"), run("systemctl", "show", "-P", "MainPID", UNIT)
    Path("/run/tgos-devices/eat").touch()                                      # the unit may write there and nowhere else in /run
    seen, end = set(), time.monotonic() + 20
    while time.monotonic() < end:
        seen.add(SWITCH.read_text().strip())
        time.sleep(0.02)
    ended = run("journalctl", "-b", "-k", "-o", "cat", "--no-pager", "--grep", "Memory cgroup out of memory: Killed process").splitlines()
    same = run("systemctl", "show", "-P", "MainPID", UNIT) == pid
    ok = closed and len(ended) == (2 if stays else 1) and (seen == {"0"} and same if stays else "1" in seen)
    bad += not ok
    print("PASS" if ok else "FAIL", f"{words or 'the unit as it is'} ({run('systemctl', 'show', '-P', 'OOMPolicy', UNIT)}): locked, and then the kernel ends a helper: {ended[-1:]}; the switch was {sorted(seen)} in the 20 s after it (0: closed); "
          f"{'the same program runs' if same else 'the program ended'}; " + run("systemctl", "show", "-p", "ActiveState,SubState,Result,NRestarts", UNIT).replace("\n", " "), flush=True)
    print("   " + run("journalctl", "-b", "-o", "cat", "--no-pager", "-n", "12", "-u", UNIT).replace("\n", "\n   "), flush=True)
print("checks failed:", bad, flush=True)
'''
SERVICE = """[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /lab/guest.py
ExecStopPost=/usr/bin/systemctl poweroff --force --force
StandardOutput=file:/dev/ttyS0
StandardError=file:/dev/ttyS0
"""


class Popen(subprocess.Popen):
    def __init__(self, argv, *a, **k):
        super().__init__([*argv, "-device", "qemu-xhci"] if argv[0].startswith("qemu-system") else argv, *a, **k)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        for name, text in {"guest.py": GUEST, "probe.py": "", "usr/bin/hostapd": ""}.items():
            (path := Path(folder, name)).parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        sys.argv[2:] = [folder]
        spec = importlib.util.spec_from_file_location("small_vm", Path(__file__).resolve().parents[2] / "network-services-sandbox/small-vm/run.py")
        vm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vm)
        vm.HERE, vm.SERVICE, subprocess.Popen = Path(folder), SERVICE, Popen
        code = vm.main()
    sys.exit(code)
