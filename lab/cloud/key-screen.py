#!/usr/bin/env python3
"""key-screen.py VM VISIT ...: a person at a VM that does not trust the TGOS kernel's key (after a BIOS update that forgot every key, for example). LAB ONLY.

GRUB opens the entry "TGOS does not start: ..." by itself, and Esc there opens the blue screen (shim's MokManager). Each VISIT says what the person does at the
blue screen this time:
  nothing    waits until its ten seconds are over
  continue   a key, then "Continue boot"
  esc        a key, then Esc in the menu
  no         "Enroll key from disk", the file, Continue, then No
  enroll     "Enroll key from disk", the file, Continue, Yes, Reboot
  view       as enroll, but looks at "View key 0" first
After the last visit the program waits for GRUB's next start and ends. Everything the screens say is printed with the time (the firmware copies its text screen to the
serial console); pictures go to the folder in SHOTS. Exit 0 when every visit went as planned."""
import os
import re
import subprocess
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("mok", LAB / "mokmanager-enroll.py")
mok = module_from_spec(spec)
spec.loader.exec_module(mok)

START = time.time()
SAY = re.compile(r"GRUB version|Booting `|Falling back|error: |Failed to boot|Boot Option Restoration|loading Boot|Press Esc once|key management|Enroll the key|Select Key|"
                 r"\.cer|View key|Continue|Reboot|^\*|CN=|Subject|Fingerprint|2[bB] [eE]9 91|80 [bB]{2} 13")


def plain(raw: bytes) -> str:
    text = re.sub(r"\x1b\[[0-9;]*[Hf]", "\n", raw.decode("utf-8", "replace"))        # the cursor goes somewhere else: a new piece of text
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>()][0-9A-Za-z]?", "", text).replace("\r", "\n")


def say(text: str) -> None:
    print(f"{time.time() - START:7.0f} s  {text}", flush=True)


class Person:
    def __init__(self, vm: str):
        self.vm, self.shots, self.n = vm, os.environ.get("SHOTS"), 0
        self.s = mok.Serial(f"{os.environ.get('LAB_ROOT', '/srv/tgos-lab')}/vms/{vm}/run/serial.sock", None)
        self.told: list[str] = []

    def tell(self) -> None:
        for line in plain(self.s.screen).split("\n"):
            line = re.sub(r"\s+", " ", re.sub(r"[│┌┐└┘─]+", " ", line)).strip()
            line = re.sub(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", "(a GUID)", line)
            if SAY.search(line) and line not in self.told[-14:]:
                self.told.append(line)
                say(f"  | {line}")

    def wait(self, pattern: str, limit: float) -> str:
        """Until one of the patterns stands on the screen; what was there before the last key does not count."""
        end = time.time() + limit
        while time.time() < end:
            self.s.pump(0.4)
            if m := re.search(pattern, plain(self.s.screen)):
                self.tell()
                return m[0]
        self.tell()
        raise TimeoutError(f"{pattern!r} was not on the screen within {limit:.0f} s")

    def shot(self, name: str) -> None:
        if self.shots:
            self.n += 1
            subprocess.run([sys.executable, LAB / "vm-display.py", self.vm, "shot", f"{self.shots}/{self.n:02}-{name}.png"], check=False, stdout=subprocess.DEVNULL)

    def key(self, key: bytes, until: str, limit: float = 60) -> None:
        self.s.screen = b""
        self.s.s.sendall(key)
        self.wait(until, limit)
        self.s.pump(1.5)

    def pick(self, downs: int, until: str) -> None:
        for _ in range(downs):
            self.s.s.sendall(mok.DOWN)
            self.s.pump(1)
        self.key(mok.ENTER, until)

    def visit(self, what: str, meanwhile=lambda: None) -> None:
        """MEANWHILE: what happens while the blue screen's menu is open and nobody presses a key."""
        found = self.wait(r"Press Esc once|Press any key to perform MOK management", 1500)
        if found.startswith("Press Esc"):
            self.shot("the-entry")
            self.key(b"\x1b", "Press any key to perform MOK management", 180)
        say(f"BLUE SCREEN: {what}")
        if what != "nothing":
            self.key(b" ", "Enroll key from disk")
            self.shot("blue-screen")
            meanwhile()
        if what == "continue":
            self.s.s.sendall(mok.ENTER)
        elif what == "esc":
            self.s.s.sendall(b"\x1b")
        elif what in ("no", "enroll", "view"):
            self.pick(1, "genuine key")
            self.pick(0, r"KERNEL-KEY\.cer")
            self.shot("files")
            self.pick(1, r"View key 0")
            if what == "view":
                self.pick(0, r"(?i)Fingerprint[\s\S]*78 0d")
                self.shot("the-key")
                self.key(b" ", r"View key 0")
            self.pick(1, r"Enroll the key")
            self.shot(what)
            if what == "no":
                self.pick(0, r"Continue boot|Enroll key from disk")
                self.s.s.sendall(mok.ENTER)
            else:
                self.pick(1, r"Reboot")
                self.shot("reboot")
                self.s.s.sendall(mok.ENTER)
        self.s.screen = b""
        self.wait(r"loading Boot\w+", 180)
        self.s.screen = b""
        say("the PC starts again")


def main() -> int:
    vm, *visits = sys.argv[1:]
    if not visits or set(visits) - {"nothing", "continue", "esc", "no", "enroll", "view"}:
        print(__doc__)
        return 2
    p = Person(vm)
    for what in visits:
        try:
            p.visit(what)
        except TimeoutError as exc:
            p.shot("stuck")
            say(f"NOT AS PLANNED: {exc}")
            return 1
    p.wait(r"Booting `[^\n]*", 300)
    say("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
