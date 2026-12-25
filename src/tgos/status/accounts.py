"""Whether an administrator's account on this PC has no password (KI-07), for `tgos status` and the dashboard. Shown only: no check, verdict or exit code depends on it, and neither the evidence for a
verifier nor `tgos status --json`, which people put into a report, has it. Only one of the words in ADVICE leaves this module, never a name, and only administrators can read what the dashboard's helper saves of it."""
from __future__ import annotations

from pathlib import Path

ADMIN, ROOT = "admin", "root"
MEANS = "Anyone at this PC, and any program, can change the whole system."
ADVICE = {ADMIN: ("An administrator account on this PC has no password", "Log in to that account, open Terminal, run `passwd` and choose a password."),
          ROOT: ("The account root on this PC has no password", "Open Terminal and run `sudo passwd -l root`. That locks the account, as TGOS comes; nothing needs it.")}


def without_password(etc: Path = Path("/etc")) -> str | None:
    """ROOT, ADMIN (a member of wheel who can log in) or "": who has an empty password; a locked one ("!") isn't empty. None: unknown, for example without root's rights."""
    try:
        people, passwords, groups = ([line.split(":") for line in (etc / name).read_text(errors="replace").splitlines()] for name in ("passwd", "shadow", "group"))
    except OSError:
        return None
    wheel = next((g for g in groups if g[0] == "wheel" and len(g) == 4), None)
    if wheel is None:
        return None
    empty = {p[0] for p in passwords if len(p) > 1 and not p[1]}
    found = [p for p in people if len(p) == 7 and (p[0] in empty if p[1] == "x" else not p[1])]
    if any(p[2] == "0" for p in found):
        return ROOT
    return ADMIN if any((p[3] == wheel[2] or p[0] in wheel[3].split(",")) and not p[6].endswith(("/nologin", "/false")) for p in found) else ""
