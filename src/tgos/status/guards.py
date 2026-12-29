"""Is one of the two protections off that TGOS keeps with a service and that no check reads? tgos-kernel-guards closes parts of the kernel to programs without root (D-264), and
tgos-devices-while-locked lets new devices wait while the PC is locked (D-273). For `tgos status` and the dashboard. Shown only: no check, verdict or exit code depends on it. Decision D-473.

It only says that a protection may be off, never that one is on: that systemd calls a service active does not show what the kernel does. Both run in both modes. Where they are
unknown to systemd (another system, an older TGOS) or systemd does not answer (a container), nothing is said. What an administrator opened in /etc/tgos is not said here either.

Nor is a service that is only late: while its start waits in systemd's queue, or runs for the first time, or while systemd is still starting the system. One that hangs is named all the
same: systemd gives it up after its time (30 s; 45 s for the second), and from then on it counts as failed, also while systemd tries again.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .collectors import system_starting, systemctl_states
from .tpminfo import Note

GUARDS = {                       # unit: (id of the note, what may happen without it, what to do when it did not start)
    "tgos-kernel-guards.service": ("KERNEL-GUARDS", "programs without root may reach parts of the kernel that TGOS closes", "Restart the PC."),
    "tgos-devices-while-locked.service": ("LOCKED-PC", "new devices may not wait while the PC is locked",       # only graphical.target starts it
                                          "It starts together with the desktop, so a PC that starts without one does not have it. Otherwise restart the PC."),
}


@dataclass
class Guards:
    units: dict = field(default_factory=dict)          # what systemd says about each; {} without an answer
    error: str | None = None
    notes: list[Note] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def judge(units: dict) -> list[Note]:
    """UNITS as systemd describes them."""
    notes = []
    for unit, (what, effect, start) in GUARDS.items():
        st = units.get(unit, {})
        load, active = st.get("load_state"), st.get("active_state")
        if load == "not-found" or active not in ("inactive", "failed", "activating", "deactivating"):
            continue
        failed = st.get("result") != "success" or st.get("restarts") != "0"                 # the second: it runs again after a failure, and `result` begins anew
        if load == "masked":
            at_start = st.get("unit_file_state") == "masked-runtime"                        # by systemd.mask= on the kernel's command line, where `systemctl unmask` does nothing
            undo = f"rpm-ostree kargs --delete-if-present=systemd.mask={unit} (spelled as rpm-ostree kargs lists it)" if at_start else f"systemctl unmask {unit}"
            notes.append(Note(f"{what}-MASKED{'-AT-START' * at_start}", "warn", f"{unit} is masked{' for this start of the PC' * at_start}, so {effect}. "
                                                                                f"If nobody did that on purpose: sudo {undo}, then restart the PC."))
        elif failed or not (st.get("job") or system_starting()):
            notes.append(Note(what, "warn", f"{unit} is not running (systemd: {active}, {st.get('sub_state')}, {st.get('result')}), so {effect}. {'Restart the PC.' if failed else start} "
                                            f"If this comes back, report it to TGOS with the output of: journalctl -b -u {unit}"))
    return notes


def read_linux() -> Guards:
    units, error = systemctl_states(tuple(GUARDS), NRestarts="restarts", Job="job")
    return Guards(units or {}, error, judge(units or {}))


def text_lines(found: Guards) -> list[str]:
    """For `tgos status`: nothing when there is nothing to say."""
    return ["TGOS's own guards:"] + [f"  [{n.level.upper()}] {n.text}" for n in found.notes] if found.notes else []
