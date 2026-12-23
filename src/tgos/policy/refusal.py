"""Refusals that begin on a day (D-331, D-332): something the judge accepts today, because PCs in use still start with it,
and will not accept from a set day on.

A reference list can carry one beside an entry (a GRUB build in grub-allowlist.json, the kernel and initrd of a release
in boot-files.json):

  {"from": "2027-01-21", "release": "0.1.9", "stable_since": "2026-12-22"}

`release` is the TGOS version that brings the repair, `stable_since` the day on which it became the version that every PC
gets, and `from` the first day on which the entry is refused. No PC may be refused before its owner had time to update,
so `from` must be at least GRACE_DAYS days after `stable_since`; anything else is no refusal but an error in the list
(ValueError). Before that day the check that will fail says so and names the day.

The day is the judge's own (UTC): a remote verifier's clock, never the attesting PC's. A PC that judges itself
(`tgos status`) uses its own clock, as every local check trusts the PC's administrator.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

GRACE_DAYS = 30
FIELDS = ("from", "release", "stable_since")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_RELEASE = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){1,2}")


@dataclass(frozen=True)
class Refusal:
    first_day: _dt.date             # refused on this day and after it
    release: str                    # the TGOS version that brings the repair
    stable_since: _dt.date          # the day that version became the stable one

    def in_force(self, day: _dt.date) -> bool:
        return day >= self.first_day

    def as_dict(self) -> dict:
        return {"from": self.first_day.isoformat(), "release": self.release, "stable_since": self.stable_since.isoformat()}

    @property
    def why_then(self) -> str:
        """Where the day comes from, for a check's text."""
        return (f"TGOS {self.release} brings the repair and has been the stable version since "
                f"{self.stable_since.isoformat()}")


def _day(raw: dict, key: str) -> _dt.date:
    v = raw.get(key)
    if not isinstance(v, str) or not _DAY.fullmatch(v):
        raise ValueError(f"a refusal's {key!r} is not a day (YYYY-MM-DD)")
    try:
        return _dt.date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"a refusal's {key!r} is no real day: {v}") from None


def parse_refusal(raw: object) -> Refusal | None:
    """The refusal of one entry, checked; None when there is none. ValueError names what is wrong."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != set(FIELDS):
        raise ValueError(f"a refusal is an object with exactly {', '.join(FIELDS)}")
    release = raw["release"]
    if not isinstance(release, str) or not _RELEASE.fullmatch(release):
        raise ValueError("a refusal's 'release' is not a TGOS version (as 0.1.10)")
    first, since = _day(raw, "from"), _day(raw, "stable_since")
    if (first - since).days < GRACE_DAYS:
        raise ValueError(f"a refusal from {first} is earlier than {GRACE_DAYS} days after {release} became the stable "
                         f"version ({since}): PCs would be refused before they had time to update")
    return Refusal(first, release, since)


def utc_today() -> _dt.date:
    return _dt.datetime.now(_dt.timezone.utc).date()
