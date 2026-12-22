#!/usr/bin/python3 -I
"""python3 -I waits.py CASE-OUTPUT > SHORT

Shortens what the lab's case `cuts-with-a-broken-update` printed on wip/base-0110-grub (E-501). A service of the lab wrote down once a second who held which lock and which programs ran;
this makes one line of it for each start: when `bootc rollback` ran, when it held /sysroot/ostree/lock, and when TuneD's own bootc call ran. Lines about other units, and the listing of
TuneD's core dump, are left out. Everything else stays word for word. Where TuneD did not fail the lab had cut its lines at 300 characters, so only the lock is to be seen there."""
import re
import sys

WATCH = re.compile(r"^\[ *[\d.]+\] bash\[\d+\]: ([\d.]+) lock: (.*?) \| (.*)$")
OTHER = re.compile(r"^\[ *[\d.]+\] (?!systemd\[1\]: (tuned|Failed to start tuned|Dependency failed for tuned))")
BLAME = re.compile(r"^ *(?:\d+min )?[\d.]+m?s \S+$")
KEEP = re.compile(r"(greenboot-healthcheck|tuned|bazzite-hardware-setup|systemd-user-sessions)\.service$")


def main(path: str) -> None:
    seen: dict[str, list[float]] = {}
    dump = cut = dumped = False

    def flush() -> None:
        for what in [w for w in seen if cut and "runs" in w]:
            del seen[what]
        if seen:
            print("    seconds after the kernel's start: " + "; ".join(f"{k} from {v[0]:.0f} to {v[-1]:.0f}" for k, v in seen.items()))
            seen.clear()

    for line in open(path, encoding="utf-8", errors="replace").read().splitlines():
        if m := WATCH.match(line):
            cut = cut or len(line) >= 300 and not dumped
            for what, found in (("`bootc rollback` runs", "bootc rollback" in m[3]), ("TuneD's bootc call runs", "set-options-for-source" in m[3]),
                                ("bootc holds /sysroot/ostree/lock", re.search(r"bootc \d+ \S+ WRITE( \d+)? /sysroot/ostree/lock", m[2]))):
                if found:
                    seen.setdefault(what, []).append(float(m[1]))
            continue
        if re.match(r"^(\+\+\+|round|uupd|RESULT|cuts-with|---)", line):
            dump = False
            flush()
            cut, dumped = False, "failed units" in line or dumped and line.startswith("---")
        if re.match(r"^\s+PID: \d+ \(tuned\)", line) or re.match(r"^#\d+ +0x|^\s+#\d+ +0x|^\s+(Module|ELF object|Stack trace)", line):
            dump = True
        if dump and not BLAME.match(line) and not line.startswith("["):
            continue
        if OTHER.match(line) or (BLAME.match(line) and not KEEP.search(line)) or not line.strip():
            continue
        print(line)
    flush()


main(sys.argv[1])
