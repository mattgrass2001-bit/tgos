"""How long the dashboard's window is busy after a button press: the time from set_busy(True), which every action calls, until GTK is idle again.

redraw_time.py REPO [old]   ("old": every page laid out, as before E-312). Needs GTK 4, libadwaita and a display (xvfb-run is enough)."""
import sys
import time

sys.path.insert(0, sys.argv[1] + "/src")
old = sys.argv[2:] == ["old"]
from tgos.dashboard import __main__ as main, app  # noqa: E402
from gi.repository import GLib  # noqa: E402

activate = app.DashboardApp.on_activate


def on_activate(self, a):
    activate(self, a)
    if old:
        self.win.stack.set_hhomogeneous(True)
        self.win.stack.set_vhomogeneous(True)

    def press():
        start = time.perf_counter()
        self.win.set_busy(True)

        def idle():
            print(f"{'old' if old else 'new'} layout: {time.perf_counter() - start:.2f} s until the window is idle again", flush=True)
            self.quit()
            return False
        GLib.timeout_add(10, idle)
        return False
    GLib.timeout_add(6000, press)


app.DashboardApp.on_activate = on_activate
app.run(main.parse_args(["--no-auto-refresh", "--no-library", "--page", "updates", "--size", "1090x990"]))
