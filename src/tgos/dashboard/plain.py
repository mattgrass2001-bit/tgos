"""Plain words for the checks that are shown and do not count (K-11, K-12, K-13, K-14, K-15, SB-5), and for a PC without a verifier.

Only words and the look of a row: a check's status, its technical text, the verdict and what a verifier reports stay as they are (D-258).
Two rows can look milder than their status, and only where the policy engine's own evidence says why, never by a text: K-11, K-13 and K-14 are grey
when nothing but the missing lab run of this TGOS version keeps them open (`only_unproven`), and K-11 is a note when the system's files have no
fs-verity yet and nothing else is wrong (`only_unsealed`)."""
from __future__ import annotations

from dataclasses import dataclass

from ..policy.checks import REPORTED_STATES

NOT_PROVEN = "NOT PROVEN YET"
NO_EFFECT = "It does not change this PC's result"
NOTHING_TO_DO = "You do not need to do anything."


@dataclass(frozen=True)
class Plain:
    title: str
    text: str
    shown: str              # the look of the row: a status of the policy engine; "n/a" is grey
    word: str               # the word at the end of the row


TITLES = {
    "K-11": "Proof of which system files were started",
    "K-12": "Kernel modules (drivers) come from this TGOS version",
    "K-13": "Security settings recorded while the PC started",
    "K-14": "Changes to the system's own settings",
    "K-15": "Security fixes of the kernel",
    "SB-5": "Security fixes of the boot loader",
}
TEXTS = {
    ("K-11", "pass"): "The PC's security chip (TPM) recorded that the system files of a published TGOS version were started.",
    ("K-11", "fail"): "TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing.",
    ("K-11", "unknown"): "This PC cannot judge it alone: a TGOS version does not hold the record of its own system files.",
    ("K-12", "pass"): "Every kernel module that the PC's security chip (TPM) recorded is one that TGOS published.",
    ("K-12", "fail"): "A kernel module was loaded that TGOS did not publish for this version, or that it has withdrawn since. It can be a driver that was "
                      "built on this PC. The details name it.",
    ("K-12", "warn"): "Every recorded kernel module is one that TGOS published. A module that was loaded without a file leaves no record, so this check cannot "
                      "say more.",
    ("K-12", "unknown"): "TGOS could not compare the loaded kernel modules with its own list.",
    ("K-13", "pass"): "The PC's security chip (TPM) recorded that the kernel's protections were on when the system started.",
    ("K-13", "fail"): "The record from the start of the PC shows a kernel protection that was not on. The details name it.",
    ("K-13", "unknown"): "TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1).",
    ("K-14", "pass"): "When this PC started, the system's settings and services were the ones that TGOS came with.",
    ("K-14", "warn"): "When this PC started, some of the system's settings or services were not the ones that TGOS came with. That is normal after you "
                      "install a driver, a launcher or a game's anti-cheat. The details name the changes.",
    ("K-14", "unknown"): "TGOS could not tell whether the system's settings were changed. The details say why.",
    ("K-15", "pass"): "The kernel, the innermost part of the system, has every published security fix that TGOS's list knows.",
    ("K-15", "warn"): "Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some "
                      "days after each new kernel. It matters when it lasts: a harmful program could use such a flaw.",
    ("K-15", "unknown"): "TGOS cannot say whether this kernel has every published security fix. The details say why.",
    ("SB-5", "pass"): "The boot loader (GRUB) has every security fix that TGOS's list knows.",
    ("SB-5", "warn"): "The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in "
                      "their hands, could use it to start changed software without these checks noticing.",
    ("SB-5", "unknown"): "TGOS could not read its whole list of boot loader fixes.",
}
UNPROVEN = ("TGOS records this at every protected start, but the project has not proven the record in a test yet. Until then this check cannot pass here, "
            "on any PC. It says nothing about your PC, good or bad.")
UNSEALED = ("On this start the system's files were not sealed yet, so a changed file would not be noticed when it is read.")
UNSEALED_TO_DO = ("TGOS normally seals them by itself, beginning a few minutes after a start, and a later restart uses the seal. If this note is still here "
                  "after two more restarts, the details and this command say why: journalctl -u tgos-verity-migrate")
TO_DO = {
    ("K-15", "warn"): "What to do: install TGOS's updates when they come.",
    ("K-15", "unknown"): "What to do: install TGOS's updates when they come.",
    ("SB-5", "warn"): "What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.",
    ("K-14", "warn"): "What to do: nothing, if you know these changes. If you do not, ask somebody you trust to look at them.",
    ("K-12", "fail"): "What to do: install TGOS's updates. If you added a driver yourself, that is the likely reason.",
}


def explain(row) -> Plain | None:
    """The plain words for one row, None for a check that has none."""
    if row.id not in TITLES or row.eac_v2:
        return None
    title = f"{TITLES[row.id]} ({row.id})"
    if row.status == "n/a":
        return Plain(title, "It does not apply to this start of the PC. " + NOTHING_TO_DO, "n/a", "N/A")
    if row.status in ("fail", "unknown") and row.id in ("K-11", "K-13", "K-14") and row.evidence.get("only_unproven") is True:
        return Plain(title, f"{UNPROVEN} {NO_EFFECT}. {NOTHING_TO_DO}", "n/a", NOT_PROVEN)
    if row.status == "fail" and row.id == "K-11" and row.evidence.get("only_unsealed") is True:
        return Plain(title, f"{UNSEALED} {NO_EFFECT}. {UNSEALED_TO_DO}", "warn", "NOTE")
    text = TEXTS.get((row.id, row.status))
    if text is None:
        return None
    if row.status == "pass":
        return Plain(title, text, "pass", row.status_label)
    if (row.id, row.status) == ("K-15", "warn"):
        first = next(iter(row.evidence.get("lacks_fixes") or ()), {}).get("published")
        text += f" The first of these fixes came out on {first}." * bool(first)
    todo = TO_DO.get((row.id, row.status), NOTHING_TO_DO)
    return Plain(title, f"{text} {NO_EFFECT}. {todo}", row.status, "NOTE" if row.status == "warn" else row.status_label)


def with_a_remote_check(rows) -> None:
    """K-13's words on a PC with a remote check. A verifier takes the state of the IOMMU and of the BPF LSM from the record of the start and not from
    what the PC says of itself (D-331), so a record that does not show them decides there, whether it is missing, cannot be read or leaves them open.
    `rows`: this PC's own checks, or those of a verifier's result. That one says itself whether it missed them: it still believes 0.1.6 to 0.1.8."""
    for row in rows:
        if row.id != "K-13" or row.shown not in ("fail", "unknown"):
            continue
        facts = row.evidence.get("facts") if row.evidence.get("requirements") else None
        facts = facts if isinstance(facts, dict) else {}
        missing = [i for i, fields in REPORTED_STATES.items() if any(facts.get(k) is None or facts.get(k) is False for k in fields)]
        if row.provenance == "verifier":
            missing = [r.id for r in rows if r.id in missing and r.status == "unknown"]
        if missing:
            row.plain = row.plain.replace(f"{NO_EFFECT}. {NOTHING_TO_DO}", REMOTE_NEEDS_IT)


REMOTE_NEEDS_IT = ("This check itself does not count. But a remote check by this TGOS version looks for two protections in this record (K-5 and IO-1), and says "
                   "\"not met\" when it does not find them there. What to do: restart the PC in Protected Gaming Mode, because TGOS makes the record during that "
                   "start, and have the PC checked again. If this stays, the details say why.")
NOTES_TITLE = "Good to know"
NOTES_TEXT = "These checks are shown for information. They do not count, and none of them changes the result at the top of this page."

NO_VERIFIER = "No remote check is set up. That is normal."
NO_VERIFIER_TEXT = ("In a remote check, a server judges proof from this PC's security chip (TPM). TGOS comes without such a server, and no game uses this page. "
                    "What TGOS measured on this PC itself is on the page Overview.")
OLD_RESULT = ("A result of an earlier remote check is still saved on this PC. TGOS cannot tell who made it, so it does not use it, whatever it says.")
