"""What the reader's hand is doing, so that the window never takes something away from under it (D-490).

A click is a press and a release on the same button. A page that is built again in between has a new button, and the click does nothing at all. The first click into a
window that waited behind another one is just that case: it brings the window forward, and the window then wants to show what is true now.
"""
from __future__ import annotations

REST = 0.4            # seconds without a press, a key or the wheel. A button that is pressed with the keyboard answers after 0.25 s
LONGEST = 30.0        # a release that never came (the window was moved with the mouse, or the PC slept) counts as one after this time


class Hands:
    def __init__(self):
        self.last: float | None = None              # the last press, release, key or turn of the wheel; also when the window came forward
        self.pressed = 0.0                          # the last press or move of a finger
        self.down = False                           # a mouse button or a finger is down

    def seen(self, now: float, down: bool | None = None):
        """Something was pressed, released or turned. `down`: whether a mouse button or a finger is down now, or None if this says nothing about it."""
        self.last = now
        if down is not None:
            self.down = down
        if down:
            self.pressed = now

    def at_work(self, now: float) -> bool:
        return self.last is not None and (0 <= now - self.last < REST or self.down and 0 <= now - self.pressed < LONGEST)

    def rested_since(self, then: float) -> bool:
        return self.last is None or self.last <= then
