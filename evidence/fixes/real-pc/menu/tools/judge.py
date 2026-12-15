"""judge.py FOLDER: does every CASE.txt that cases.sh wrote show what must happen? For each case: lines that must come in this order, lines that must not be there at all, and how often
GRUB's menu comes (every restart and every way back to the menu counts). Every text is also judged as if it belonged to the other cases: a rule that accepts everything would show there."""
import sys
from pathlib import Path

KEY = "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel"                # the entry in the menu
NEW, OLD = "TGOS 45.20261125-tgos.0.1.7 (ostree:0)", "TGOS 45.20261124-tgos.0.1.6 (ostree:1)"        # the two systems; the first is the default
BAD, FIRST = ":bad shim signature.", ":you need to load the kernel first."
NARROW = [":bad shim", ":you need to"]                                                                # the same on 80 columns, which GRUB also has after a blue screen in the same start
BY_ITSELF, DEAD_END, RUNS = "Falling back to `TGOS does not start", "Failed to boot both default and fallback entries.", "MINI: THE TGOS KERNEL RUNS"
TEXT = ['"bad shim signature": this PC most likely does not trust the key of the TGOS', "2. Enroll key from disk", "4. TGOS-KERNEL-KEY.cer", "5. Continue, then Yes, then Reboot",
        "Press Esc once to open the blue screen."]
BLUE = ["Opening the blue screen ...", "Shim UEFI key management", "Press any key to perform MOK management", "Booting in 10 seconds"]
LIST = ["Perform MOK management", "Enroll key from disk", "Select Key"]
ENROLL = [*BLUE, *LIST, "EFI-SYSTEM", "TGOS-KERNEL-KEY.cer", "[Enroll MOK]", "Continue", "Enroll the key(s)?", "Reboot", "GRUB version"]
FAILS = [f"Booting `{NEW}'", BAD, FIRST]
HELPED = [BY_ITSELF, *TEXT]
EXPECT = {                                                                                            # case: (in this order, never, GRUB menus)
    "old": ([*FAILS, DEAD_END], [KEY, TEXT[0], RUNS], 2),
    "no-key-file": ([*FAILS, DEAD_END], [KEY, TEXT[0], RUNS], 2),
    "no-mokmanager": ([*FAILS, DEAD_END], [KEY, TEXT[0], RUNS], 2),
    "not-secure": ([f"Booting `{NEW}'", RUNS], [KEY, BAD, TEXT[0]], 1),
    "missed-request": (["Shim UEFI key management", KEY, f"Booting `{NEW}'", *NARROW, *HELPED, *ENROLL, f"Booting `{NEW}'", RUNS], [DEAD_END], 2),
    "by-hand": ([KEY, BAD, FIRST, "*" + KEY, *TEXT, *ENROLL, f"Booting `{NEW}'", RUNS], [BY_ITSELF, DEAD_END], 3),
    "boot-password": ([*FAILS, BY_ITSELF, "Enter username:", "Enter password:", "error: Authentication error.", "*" + KEY, "Enter username:", "Enter password:", *TEXT], [BLUE[0], RUNS], 2),
    "time-over": ([*FAILS, *HELPED, "GRUB version", "*" + NEW], [BLUE[0], BLUE[1], RUNS], 2),
    "missed-countdown": ([*FAILS, *HELPED, *BLUE, "GRUB version", *FAILS, *HELPED], [LIST[0], RUNS], 2),
    "esc-three-times": ([*FAILS, *HELPED, *BLUE, "Perform MOK management", "Enroll key from disk"], [LIST[2], RUNS], 1),
    "general-next": ([f"Booting `{NEW} - General (developer) mode'", BAD, FIRST, *HELPED, "next_entry= "], [DEAD_END, RUNS], 1),
    "own-fallback": ([*FAILS, f"Falling back to `{OLD}'", DEAD_END, KEY], [BY_ITSELF, TEXT[0], RUNS], 2),
    "damaged-kernel": ([*FAILS, *HELPED], [BLUE[0], RUNS], 1),
    "no-name": ([*FAILS, *HELPED, *BLUE, *LIST, "PciRoot(0)/", "TGOS-KERNEL-KEY.cer"], ["EFI-SYSTEM", RUNS], 1),
    "nvme-no-name": ([*FAILS, *HELPED, *BLUE, *LIST, "EFI-SYSTEM", "PciRoot(0)/", "TGOS-KERNEL-KEY.cer", *ENROLL[-5:], f"Booting `{NEW}'", RUNS], [DEAD_END], 2),
    "two-disks": ([*FAILS, *HELPED, *BLUE, *LIST, "EFI-SYSTEM", "WINDOWS", "TGOS-KERNEL-KEY.cer"], [RUNS], 1),
    "counter-2": ([*FAILS, *HELPED, *ENROLL, f"Booting `{NEW}'", RUNS, "boot_counter=0 "], [DEAD_END], 2),
    "counter-0": ([f"Booting `{OLD}'", BAD, FIRST, *HELPED, *ENROLL, f"Booting `{OLD}'", RUNS, "boot_counter=-1 "], [DEAD_END], 2),
    "screen-80x25": ([KEY, f"Booting `{NEW}'", *NARROW, *HELPED], [BLUE[0], DEAD_END, RUNS], 1),
}


def judge(case: str, text: list[str]) -> str:
    """"" when the text shows the case, else what is wrong."""
    want, never, menus = EXPECT[case]
    at = 0
    for w in want:
        at = next((n + 1 for n in range(at, len(text)) if w in text[n]), 0)
        if not at:
            return f"not there, or not in this order: {w!r}"
    if (n := sum(line.startswith("GRUB version") for line in text)) != menus:
        return f"GRUB's menu came {n} times, not {menus}"
    return next((f"must not be there: {n!r}" for n in never if any(n in line for line in text)), "")


if __name__ == "__main__":
    texts = {c: (Path(sys.argv[1]) / f"{c}.txt").read_text().splitlines() for c in EXPECT}
    wrong = {c: judge(c, t) for c, t in texts.items()}
    for c, w in wrong.items():
        others = [o for o in EXPECT if o != c and not judge(o, texts[c])]
        print(f"{'FAIL' if w else 'PASS'}  {c}{': ' + w if w else ''}" + (f"   (would also pass as: {', '.join(others)})" if others else ""))
    sys.exit(any(wrong.values()))
