"""K-14: how many of the system's local settings TGOS's initrd found changed on a Protected Gaming Mode start (TGOS-MB-5, D-335,
E-650).

The deployment's digest (K-11) covers /usr. It does not cover /etc and /var, where an administrator adds or changes a service, a
drop-in, a udev rule or a library that every program loads. So the initrd compares them before anything of the system runs
(image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-read-settings.sh) and measures one word right after the posture word:

  tgos-settings:v1;services=<n>;dropins=<n>;...;other=<n>          one number for each of KINDS, in this order
  tgos-settings:unreadable                                         it could not be read, or took too long

<n> is 0 to 9, `many` for more, `?` where something of that kind could not be read. It counts what differs from /usr/etc, the copy of
/etc in the mounted deployment, and what lies in the places of /var that a start reads. The word holds numbers only: a verifier learns
no name, no content and no digest of a player's setting. The names stay on the PC (NAMES, readable by root only), for `tgos status`.

What a word shows is the state before the system ran. It proves something only where K-11's word does (checks.pcr11_reading()). It does
not say that a change is bad: a game's own anti-cheat service, a launcher's service or a driver tool is one too. So K-14 is shown and
not counted (D-335).
"""
from __future__ import annotations

import re
from pathlib import Path

PREFIX = "tgos-settings:"
UNREADABLE = PREFIX + "unreadable"
# kind -> what it means, as a result says it
KINDS: dict[str, str] = {
    "services": "services added or changed",
    "dropins": "changes to the options of services",
    "switches": "services switched on or off",
    "loader": "libraries or variables given to every program",
    "kernel": "settings of the kernel and its modules",
    "devices": "device rules",
    "rights": "rules about logins and rights",
    "scripts": "scripts run at a login or an event",
    "programs": "programs put before the system's own",
    "extensions": "extensions and files laid over the system at a start",
    "mounts": "drives or folders mounted over the system",
    "other": "other settings of the system",
}
MANY = "many"                                   # more than 9
UNREAD = "?"
WORD = re.compile(PREFIX + "v1" + "".join(rf";{k}=([0-9]|many|\?)" for k in KINDS))

NAMES = Path("/run/tgos-settings/changed")
MAX_NAMES_BYTES = 4 << 20
HOW = {"A": "added", "M": "changed", "D": "removed"}


def parse(word: str) -> dict[str, int | str] | None:
    """kind -> 0 to 9, MANY or UNREAD; None for a word that is not version 1's."""
    m = WORD.fullmatch(word)
    return {k: int(v) if v.isdigit() else v for k, v in zip(KINDS, m.groups())} if m else None


def changed(kinds: dict[str, int | str]) -> dict[str, int | str]:
    """The kinds with a number other than 0 that was read."""
    return {k: n for k, n in kinds.items() if n not in (0, UNREAD)}


def in_words(kinds: dict[str, int | str]) -> str:
    return ", ".join(f"{KINDS[k]}: {'more than 9' if n == MANY else n}" for k, n in kinds.items())


def names(path: Path = NAMES) -> list[tuple[str, str, str]] | None:
    """(kind, added | changed | removed, name) as the initrd wrote them on this start; None when there is no list or it cannot be read
    (it is root's). A name as a result may show it: control characters and what is not UTF-8 are `?`."""
    try:
        with open(path, "rb") as f:
            blob = f.read(MAX_NAMES_BYTES + 1)
    except OSError:
        return None
    if len(blob) > MAX_NAMES_BYTES:
        return None
    out = []
    for record in blob.split(b"\0")[:-1]:
        kind, how, name = (record.decode("utf-8", "replace").split(" ", 2) + ["", ""])[:3]
        if kind not in KINDS or how not in HOW:
            return None
        out.append((kind, HOW[how], "".join(c if c.isprintable() else "?" for c in name)))
    return sorted(out)


def fits(listed: list[tuple[str, str, str]], kinds: dict[str, int | str]) -> bool:
    """Whether the list has as many names of each kind as the measured word says."""
    count = {k: sum(1 for kind, _, _ in listed if kind == k) for k in KINDS}
    return all(n == UNREAD or n == (count[k] if count[k] <= 9 else MANY) for k, n in kinds.items())
