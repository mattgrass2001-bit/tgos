#!/usr/bin/python3
"""Writes down what the base's SDL knows of controllers, for tgos.console.buttons: controllers.py ROOT TARGET

Linux only counts the buttons of a controller that has no driver of its own. Which one lies where stands in SDL's list of controllers, and that list is part of the library: a line of text
for each. The library's table of makes says which numbers are PlayStation and Nintendo controllers. Both are taken as they are; lines that only SDL's own drivers can use are left out.
Nothing is found when SDL writes them another way, and then the build stops: without them the button for yes would go back on many controllers.
"""
import re
import struct
import sys
from pathlib import Path

MAKES = {33: "playstation", 34: "playstation", 45: "playstation", 48: "playstation", 38: "nintendo", 39: "nintendo", 40: "nintendo", 41: "nintendo", 42: "switch"}      # EControllerType in SDL's controller_type.h
ENTRY = struct.Struct("<HHI8x")         # product, maker, kind, a name that is mostly empty
ONE = struct.pack("<HHI", 0x05C4, 0x054C, 34)       # Sony's first controller for the PlayStation 4: the table is around it


def lines(data: bytes) -> list[str]:
    texts = re.findall(rb"(?<=\0)[0-9a-f]{32},[^\0\n]*(?=\0)", data)
    found = [line.decode("utf-8", "replace") for text in texts for line in re.split(rb"(?=[0-9a-f]{32},)", text) if b",a:b" in line]        # SDL 3.4.22 forgot a comma twice: three lines in one
    return [line for line in found if not (line[12:16] == line[20:24] == "0000" and line[28:32] != "0000")]      # the last two bytes name the driver of SDL that a line is for


def makes(data: bytes) -> dict[str, str]:
    first = last = data.find(ONE)
    if first < 0:
        return {}
    kind = lambda at: ENTRY.unpack_from(data, at)[2] if 0 <= at <= len(data) - ENTRY.size else 0
    while 0 < kind(first - ENTRY.size) < 64:
        first -= ENTRY.size
    while 0 < kind(last) < 64:
        last += ENTRY.size
    return {f"{maker:04x}:{product:04x}": MAKES[number] for product, maker, number in ENTRY.iter_unpack(data[first:last]) if number in MAKES}


if __name__ == "__main__":
    library, target = Path(sys.argv[1]) / "usr/lib64/libSDL3.so.0", Path(sys.argv[2])
    sdl = library.read_bytes() if library.is_file() else b""
    rows, numbers = lines(sdl), makes(sdl)
    if len(rows) < 100 or len(numbers) < 50:
        sys.exit(f"console mode: libSDL3.so.0 of the base has {len(rows)} lines for controllers and {len(numbers)} numbers of PlayStation and Nintendo controllers where we look for them, and that is too few")
    target.write_text("# Written by packaging/console/controllers.py: a part of what libSDL3.so.0 of this system says of controllers (zlib license, /usr/share/licenses/tgos/LICENSE.console-sdl)\n"
                      + "".join(f"{row}\n" for row in rows) + "".join(f"{number} {make}\n" for number, make in sorted(numbers.items())), encoding="utf-8")
