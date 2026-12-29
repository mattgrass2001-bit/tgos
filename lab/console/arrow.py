#!/usr/bin/python3
"""Says where the arrow of the mouse is on the screen, "X Y", or "none". LAB ONLY. Two pictures by KWin, one with the pointer and one without, are the same when nothing is drawn for it.
KWin gives them to this program only with KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 in its surroundings. The third picture shows whether something else has moved meanwhile, and then it tries again."""
import gc
import os
import threading
import time

from gi.repository import Gio, GLib

BUS = Gio.bus_get_sync(Gio.BusType.SESSION)


def picture(pointer: bool) -> tuple[int, bytes]:
    """The bytes of a line, and all of them."""
    r, w = os.pipe()
    files = Gio.UnixFDList.new()
    at, got = files.append(w), bytearray()
    os.close(w)

    def read() -> None:
        while part := os.read(r, 1 << 20):
            got.extend(part)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    how = {"native-resolution": GLib.Variant("b", True), "include-cursor": GLib.Variant("b", pointer)}
    said, _ = BUS.call_with_unix_fd_list_sync("org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "CaptureWorkspace", GLib.Variant("(a{sv}h)", (how, at)),
                                              GLib.VariantType("(a{sv})"), 0, 20000, files, None)
    del files
    gc.collect()                                            # closes the other end, or the reader never comes to its own
    reader.join(20)
    os.close(r)
    return said.unpack()[0]["stride"], bytes(got)


def differs(stride: int, a: bytes, b: bytes) -> list[tuple[int, int]]:
    """The first point of each line that is not the same: (line, column)."""
    return [(n // stride, next(i for i in range(stride) if a[n + i] != b[n + i]) // 4) for n in range(0, len(a), stride) if a[n:n + stride] != b[n:n + stride]]


for _ in range(8):
    stride, without = picture(False)
    _, with_it = picture(True)
    if picture(False)[1] == without:
        found = differs(stride, without, with_it)
        print(f"{min(x for _, x in found)} {found[0][0]}" if found else "none")
        break
    time.sleep(1)
else:
    print("the screen does not come to rest")
