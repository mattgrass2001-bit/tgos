"""Whether an administrator's account on this PC has no password (KI-07), for `tgos status` and the dashboard. Shown only: no check, verdict or exit code depends on it, and the evidence for a
verifier doesn't have it. Only yes, no or unknown leaves this module, never a name: every account can read the dashboard's snapshot."""
from __future__ import annotations

from pathlib import Path

TITLE = "An administrator account on this PC has no password"
MEANS = "Anyone at this PC, and any program, can change the whole system."
DO = "Log in to that account, open Konsole, run `passwd` and choose a password."


def admin_without_password(etc: Path = Path("/etc")) -> bool | None:
    """Whether a member of wheel who can log in has an empty password; a locked one ("!") isn't empty. None: unknown, for example without root's rights."""
    try:
        people, passwords, groups = ([line.split(":") for line in (etc / name).read_text(errors="replace").splitlines()] for name in ("passwd", "shadow", "group"))
    except OSError:
        return None
    wheel = next((g for g in groups if g[0] == "wheel" and len(g) == 4), None)
    if wheel is None:
        return None
    empty = {p[0] for p in passwords if len(p) > 1 and not p[1]}
    admins = [p for p in people if len(p) == 7 and (p[3] == wheel[2] or p[0] in wheel[3].split(",")) and not p[6].endswith(("/nologin", "/false"))]
    return any(p[0] in empty if p[1] == "x" else not p[1] for p in admins)
