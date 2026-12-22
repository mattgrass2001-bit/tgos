#!/usr/bin/env python3
"""KI-205: what the dashboard's window shows while it stays open, with the real GTK 4 and libadwaita (Xvfb, no graphics card).

    xvfb-run -a dbus-run-session -- /usr/bin/python3.12 evidence/edge-cases-1.0/tools/open_window.py [--src OTHER_SRC]

The files of root are a genuine capture (tests/fixtures), with a result signed by a test key that expires 25 s after the start and a
snapshot that becomes 15 minutes old after 45 s. After 65 s a new snapshot arrives (what the check after a sleep writes), with a failed
check. Nobody touches the window. Every 5 s the texts on it are printed. `--src` runs another version's src/tgos."""
import base64
import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = Path(sys.argv[2]).resolve() if sys.argv[1:2] == ["--src"] else ROOT / "src"
sys.path[:0] = [str(SRC)]
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from tgos.dashboard import __main__ as main  # noqa: E402
from tgos.dashboard import app, model, sources  # noqa: E402
from tgos.verifier.service import canonical  # noqa: E402

GLib, Gtk = app.GLib, app.Gtk
start = time.time()
work = Path(tempfile.mkdtemp())
key = Ed25519PrivateKey.generate()
pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
status = json.loads((ROOT / "tests/fixtures/snapshot-dash-fc45-protected.json").read_text())
signed = status["last_attestation"]
signed["result"].update(issued_at=int(start) - 575, expires_at=int(start) + 25)
signed["signature"], signed["verifier_public_key"] = base64.b64encode(key.sign(canonical(signed["result"]))).decode(), pub
status["meta"]["generated_at"] = int(start) - model.STALE_AFTER_SECONDS + 45


def write(name, text):
    p = work / f".{name}"
    p.write_text(text)
    p.rename(work / name)
    (work / name).chmod(0o644)
    return work / name


sources.STATUS_SNAPSHOT = write("status.json", json.dumps(status))
sources.ATTESTATION_LATEST = write("latest.json", json.dumps(signed))
sources.ATTEST_RUN = work / "attest-last.json"
conf = write("attestation.conf", f"VERIFIER_URL=http://127.0.0.1:1\nVERIFIER_PUBLIC_KEY={pub}\n")
sources.ATTESTATION_CONF = conf
sources.load_attestation_conf.__defaults__ = (conf,)
sources.local_boot_id = lambda: status["meta"]["boot_id"]


def texts(widget):
    out = []
    if isinstance(widget, Gtk.Label):
        out.append(widget.get_text())
    child = widget.get_first_child()
    while child is not None:
        out += texts(child)
        child = child.get_next_sibling()
    return out


def look(win):
    shown = [t for page in win.pages.values() for t in texts(page)]
    verdict = next((t for t in shown if t.startswith(("MET", "NOT MET", "NO DATA"))), "?")
    source = next((m[1] for t in shown if (m := re.search(r"measured .*?\((.*?ago)\)", t))), "?")
    lifetime = next((shown[i + 1] for i, t in enumerate(shown) if t == "Signed lifetime"), "?")
    banner = win.stale_banner.get_title() if win.stale_banner.get_revealed() else "-"
    current = [t for t in shown if "NOT CURRENT" in t or "EXPIRED" in t]
    print(f"{time.time() - start:5.0f} s | verdict: {verdict} | snapshot {source} | lifetime: {lifetime} | said to be old: {bool(current)} | "
          f"banner: {banner}", flush=True)


def tick(application):
    win = application.win
    if win is None:
        return True
    look(win)
    t = time.time() - start
    if t > 62 and not (work / "sent").exists():
        (work / "sent").write_text("")
        new = json.loads(json.dumps(status))
        new["meta"]["generated_at"] = int(time.time())
        new["verdict"].update(state="not_met", failing=["PM-2"])
        write("status.json", json.dumps(new))
        print("       a new snapshot arrives: NOT MET, failing PM-2", flush=True)
    if t > 85:
        application.quit()
        return False
    return True


args = main.parse_args(["--no-auto-refresh"])
application = app.DashboardApp(args)
GLib.timeout_add_seconds(5, tick, application)
application.run([])
