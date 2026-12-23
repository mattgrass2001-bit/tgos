#!/usr/bin/python3
"""Stop the build when the limits of the two services that read what comes from the radio and the network no longer fit the base (KI-352, D-306).

usage: network-services.py [ROOT]

usr/lib/systemd/system/{wpa_supplicant,avahi-daemon}.service.d/20-tgos-sandbox.conf take rights from them. Three things would make that useless or worse, and none of them shows in a start that works:

- `NoNewPrivileges=` or `DynamicUser=` in the base's unit or beside it. Fedora's SELinux policy allows the change from init_t to the service's own domain only without them, so the program would keep init_t.
  TGOS's files must not set them, and when the base does, its policy has to be read first. Another account (`User=`, `PAMName=`) needs other rights than those that were read.
- Another program, or another way to start or configure it than the one that was read, which may need other rights or folders.
- A word that this systemd does not know. It leaves the line out and goes on.
Whoever stops here reads the new unit, runs evidence/fixes/network-services-sandbox/small-vm/run.py on the new base, and changes AS_READ.
"""
import re
import subprocess
import sys
from pathlib import Path

OURS = "20-tgos-sandbox.conf"
UNITS = "usr/lib/systemd/system"
AS_READ = {                                                                     # Bazzite 45.20261221: how each is started
    "wpa_supplicant.service": "/usr/sbin/wpa_supplicant -c /etc/wpa_supplicant/wpa_supplicant.conf -u $INTERFACES $DRIVERS $OTHER_ARGS",
    "avahi-daemon.service": "/usr/bin/avahi-daemon -s",
}
SETTINGS = {                                                                    # and the lines of its settings that say something
    "etc/sysconfig/wpa_supplicant": ['INTERFACES=""', 'DRIVERS=""', 'OTHER_ARGS="-s"'],
    "etc/wpa_supplicant/wpa_supplicant.conf": ["ctrl_interface=/var/run/wpa_supplicant", "ctrl_interface_group=wheel"],
}
NOT_READ = re.compile(r"^\s*(NoNewPrivileges|DynamicUser|User|PAMName)\s*=(?!\s*(?:no|false|off|0|root)?\s*$)", re.M)


def beside(root: Path, unit: str) -> list[Path]:
    """The files that systemd reads beside a unit: for all services, for those whose name begins alike up to a dash, and for this one."""
    name = unit.removesuffix(".service")
    folders = ["service.d"] + [f"{name[:i + 1]}.service.d" for i, letter in enumerate(name) if letter == "-"] + [f"{unit}.d"]
    return [f for folder in folders for top in ("usr/lib", "etc") for f in sorted((root / top / "systemd/system" / folder).glob("*.conf"))]


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    for unit, start in AS_READ.items():
        if not (root / UNITS / unit).is_file():
            return f"{unit} is not there: read what the base has in its place now"
        files = [root / UNITS / unit] + beside(root, unit)
        if root / UNITS / f"{unit}.d" / OURS not in files:
            return f"{unit} has no limits: {OURS} is missing"
        starts = [line.partition("=")[2].strip() for f in files for line in f.read_text().splitlines() if re.match(r"\s*ExecStart\s*=", line)]
        if starts != [start]:
            return f"{unit} is started in another way than the one that was read: {starts}"
        for f in files:
            if found := NOT_READ.search(f.read_text()):
                why = "is not root's any more" if found[1] in ("User", "PAMName") else "may stay in init_t, SELinux's domain for systemd itself"
                return f"{f.relative_to(root)} sets {found[1]}: with it {unit} {why}; read the policy and the program first"
    for name, as_read in SETTINGS.items():
        lines = [line.strip() for line in (root / name).read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")] if (root / name).is_file() else None
        if lines != as_read:
            return f"/{name} is another one than the one that was read: {lines}"
    for unit in AS_READ:                                                        # systemd's own reader: whether it knows each word, and what it makes of all together (without the limits 9.4 of 10; on a running PC it says 9.6)
        done = subprocess.run(["systemd-analyze", "security", "--offline=true", "--threshold=40", "--no-pager", f"--root={root}", unit], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if wrong := [line for line in done.stdout.splitlines() if OURS in line]:
            return f"systemd does not take the limits as they stand: {'; '.join(wrong)}"
        if done.returncode or "Overall exposure level" not in done.stdout:
            return f"the limits of {unit} have no effect, or systemd-analyze could not look: {done.stdout[-300:]}"
    return None


if __name__ == "__main__":
    if why := main(Path(sys.argv[1] if len(sys.argv) > 1 else "/")):
        sys.exit(f"network-services.py: {why}")
    print("network-services.py: the limits of wpa_supplicant and avahi-daemon fit this base")
