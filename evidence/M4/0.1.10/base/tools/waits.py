#!/usr/bin/python3 -I
"""python3 -I waits.py CASE-OUTPUT > SHORT

Shortens what the lab's case `cuts-with-a-broken-update` printed on wip/base-0110-grub (E-501). A service of the lab wrote down once a second who held which lock and which programs ran, with
what the kernel says each one waits for; this makes one line of it for each start. Lines about other units, and the listing of TuneD's core dump, are left out. Everything else stays word for word.
Where TuneD did not fail the lab had cut its lines at 300 characters and after the first 40, so only the lock is to be seen there, and only to that moment."""
import collections
import re
import sys

WATCH = re.compile(r"^\[ *[\d.]+\] bash\[\d+\]: ([\d.]+) lock: (.*?) \|(.*)$")
PROGRAM = re.compile(r"(?:^| )(\d+) \d+ ([RSDZTI])\S* (\S+) (bootc rollback|bootc loader-entries set-options-for-source)")
OTHER = re.compile(r"^\[ *[\d.]+\] (?!systemd\[1\]: (tuned|Failed to start tuned|Dependency failed for tuned))")
BLAME = re.compile(r"^ *(?:\d+min )?[\d.]+m?s \S+$")
KEEP = re.compile(r"(greenboot-healthcheck|tuned|bazzite-hardware-setup|systemd-user-sessions)\.service$")
NAMES = {"bootc rollback": "`bootc rollback`", "bootc loader-entries set-options-for-source": "TuneD's bootc call"}
SLEEPS = {"R": "running", "D": "waiting for the disk", "S": "asleep"}


def main(path: str) -> None:
    looks: dict[str, list[tuple[float, str]]] = {}
    lines, dump, cut, dumped = 0, False, False, False

    def flush() -> None:
        nonlocal lines
        said = []
        for what, seen in looks.items():
            if cut and what != "lock":
                continue
            states = collections.Counter(state for _, state in seen if state)
            more = " at least" if cut and lines == 40 and what == "lock" else ""
            said.append(f"{'bootc holds /sysroot/ostree/lock' if what == 'lock' else what} from {seen[0][0]:.0f} to{more} {seen[-1][0]:.0f}"
                        + (f" ({', '.join(f'{n} looks {s}' for s, n in states.most_common())})" if states else ""))
        if said:
            print("    seconds after the kernel's start: " + "; ".join(said))
        looks.clear()
        lines = 0

    for line in open(path, encoding="utf-8", errors="replace").read().splitlines():
        if m := WATCH.match(line):
            cut, lines = cut or len(line) >= 300 and not dumped, lines + 1
            if re.search(r"bootc \d+ \S+ WRITE( \d+)? /sysroot/ostree/lock", m[2]):
                looks.setdefault("lock", []).append((float(m[1]), ""))
            for pid, state, _, program in PROGRAM.findall(m[3]):
                looks.setdefault(f"{NAMES[program]} (process {pid})", []).append((float(m[1]), SLEEPS.get(state, state)))
            continue
        if re.match(r"^(\+\+\+|round|uupd|RESULT|cuts-with|---)", line):
            flush()
            dump, cut, dumped = False, False, "failed units" in line or dumped and line.startswith("---")
        if re.match(r"^\s+PID: \d+ \(tuned\)", line) or re.match(r"^#\d+ +0x|^\s+#\d+ +0x|^\s+(Module|ELF object|Stack trace)", line):
            dump = True
        if dump and not BLAME.match(line) and not line.startswith("["):
            continue
        if OTHER.match(line) or (BLAME.match(line) and not KEEP.search(line)) or not line.strip():
            continue
        print(line)
    flush()


main(sys.argv[1])
