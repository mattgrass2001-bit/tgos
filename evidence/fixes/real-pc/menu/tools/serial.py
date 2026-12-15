"""serial.py SERIAL.LOG [FROM BYTE]: what the firmware, shim, MokManager and GRUB wrote on the text screen, as plain lines (the firmware copies its screen to the serial console).
Only lines that say where the PC is. A line that was there a moment ago (a menu line drawn again when the mark moves, the countdown) is left out; a new menu screen starts over."""
import re
import sys

raw = open(sys.argv[1], "rb").read()[int(sys.argv[2]) if len(sys.argv) > 2 else 0:].decode("utf-8", "replace")
text = re.sub(r"\x1b\[[0-9;]*[Hf]", "\n", raw)                    # the cursor goes somewhere else: a new piece of text
text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>()][0-9A-Za-z]?", "", text).replace("\r", "\n")
KEEP = re.compile(r"GRUB version|Booting `|Falling back|error: |Press any key|Failed to boot|Enter (username|password)|this PC most likely|Press Esc|Opening the blue|"
                  r"executed automatically in 5s|key management|Booting in 10|Perform MOK|Enroll|Select Key|Continue|TGOS-KERNEL|EFI-SYSTEM|WINDOWS|^PciRoot|View key|Reboot|MINI: |TGOS 45|TGOS \(Baz|"
                  r"TGOS does not|UEFI Firmware")
out, screen = [], []
for line in text.split("\n"):
    line = re.sub(r"\s+", " ", re.sub(r"[│┌┐└┘─]+", " ", line)).strip()
    line = re.sub(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", "(a GUID)", line)
    if line.startswith("GRUB version"):
        screen = []
    if KEEP.search(line) and line not in screen[-12:]:
        out.append(line)
        screen.append(line)
print("\n".join(out))
