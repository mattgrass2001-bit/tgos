"""lab/vm-display.py: the pointer of a VM."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("vm_display", Path(__file__).parents[1] / "lab/vm-display.py")
DISPLAY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DISPLAY)


class Guest(DISPLAY.Qmp):
    """The kernel of the VM hands on only the values that change. Every new screen asks where the pointer is from then on."""
    def __init__(self):
        self.size, self.kernel, self.screen, self.clicked = (1920, 1080), {}, {}, []

    def cmd(self, name, **given):
        assert name == "input-send-event"
        for event in given["events"]:
            data = event["data"]
            if event["type"] == "abs":
                assert 0 <= data["value"] <= 32767
                if self.kernel.get(data["axis"]) != data["value"]:
                    self.kernel[data["axis"]] = self.screen[data["axis"]] = data["value"]
            elif data["down"]:
                self.clicked.append(tuple(round(self.screen[axis] * (size - 1) / 32767) for axis, size in zip("xy", self.size)) if len(self.screen) == 2 else None)


def test_a_second_click_at_the_same_place_reaches_a_screen_that_started_since(monkeypatch):
    monkeypatch.setattr(DISPLAY.time, "sleep", lambda s: None)
    for at in (960, 762), (0, 0), (1919, 1079), (3, 1079):
        guest = Guest()
        for _ in range(2):
            guest.screen = {}                                          # a new sign-in screen
            guest.pointer("%d,%d" % at, 1)
        assert guest.clicked == [at, at]
