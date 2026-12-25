"""Somebody else who is still logged in on this PC: a restart ends their programs too, and what isn't saved there is gone. logind tells everybody who is logged in, without a password."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

LOGINCTL = "/usr/bin/loginctl"
SECONDS = 2                          # for each of the two questions to logind; it answers in a few hundredths of one
LOSES = "Somebody else is still logged in on this PC and loses what isn't saved."


def _loginctl(*words: str) -> str:
    try:
        return subprocess.run([LOGINCTL, *words], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=SECONDS).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _asks() -> int:
    """The number of the account that asks. With sudo and pkexec this program runs as root for somebody, whose own desktop isn't somebody else's."""
    me = os.getuid()
    behind = [os.environ.get(name, "") for name in ("SUDO_UID", "PKEXEC_UID")] if me == 0 else []
    return next((int(uid) for uid in behind if re.fullmatch("[0-9]{1,10}", uid)), me)


def somebody_else(uid: int | None = None) -> bool:
    """Whether another account has a desktop or a text session open, one over the network too. The login screen, jobs in the background and a session that is ending are none.
    Without an answer it is no: nobody is asked about something that isn't known."""
    me = _asks() if uid is None else uid
    try:
        theirs = [s["session"] for s in json.loads(_loginctl("list-sessions", "--json=short")) if s["class"] == "user" and s["uid"] != me]
    except (ValueError, TypeError, KeyError):
        return False
    said = _loginctl("show-session", "-p", "Type", "-p", "State", *theirs) if theirs else ""         # the list doesn't say which one is ending
    for one in said.split("\n\n"):
        about = dict(line.split("=", 1) for line in one.splitlines() if "=" in line)
        if about.get("State", "closing") != "closing" and about.get("Type", "unspecified") != "unspecified":
            return True
    return False


def ask_first() -> int:
    """The question of `ujust tgos-mode` before the password, only when somebody else is logged in. The exit code: 0 go on, 1 don't."""
    if not somebody_else():
        return 0
    print(f"{LOSES}\nRestart anyway? [y/N] ", end="", flush=True)
    answer = sys.stdin.readline() if sys.stdin else ""
    if not answer or not sys.stdin.isatty():
        print(answer.strip())                                    # a log shows what was answered
    if answer.strip().lower().startswith("y"):
        return 0
    print("Nothing was changed." if answer else "Nobody answered, so nothing was changed. Run this in Terminal to answer, or log the other person out first.")
    return 1
