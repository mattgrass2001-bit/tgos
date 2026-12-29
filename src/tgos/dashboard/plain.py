"""Plain words for the checks that are shown and do not count (K-11, K-12, K-13, K-14, K-15, SB-5), and for a PC without a verifier.

Only words and the look of a row: a check's status, its technical text, the verdict and what a verifier reports stay as they are (D-258).
Some rows can look milder than their status, and only where the policy engine's own evidence says why, never by a text: K-11, K-13 and K-14 are gray
when nothing but the missing mark of this TGOS version's initrd keeps them open (`only_unproven`), K-11 also when nothing is open but that a version cannot
hold the record of its own files (`only_unlisted`, D-380), and K-15 while a repair has not been out for longer than updates normally take (`overdue`
is False, D-381). K-11 is a note when the system's files have no fs-verity yet and nothing else is wrong (`only_unsealed`), and gray while TGOS is about
to give it to them (`seal_coming`, D-383)."""
from __future__ import annotations

import datetime
from dataclasses import dataclass

from ..policy.checks import REPORTED_STATES

NOT_PROVEN = "NOT JUDGED"
NOT_JUDGED = "NOT JUDGED HERE"
NONE_KNOWN = "NONE KNOWN"
WITH_UPDATE, WITH_RESTART = "WITH AN UPDATE", "WITH A RESTART"
ON_ITS_WAY = (WITH_UPDATE, WITH_RESTART)          # gray, and still a fact about this PC: the simple view shows these rows too
NO_EFFECT = "It doesn't change this PC's result"
NOTHING_TO_DO = "You don't need to do anything."


@dataclass(frozen=True)
class Plain:
    title: str
    text: str
    shown: str              # the look of the row: a status of the policy engine; "n/a" is gray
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
    ("K-11", "fail"): "TGOS couldn't prove from the PC's security chip (TPM) which system files were started. The details say what was missing.",
    ("K-11", "unknown"): "TGOS can't tell which system files were started, because it can't trust the record of this start. The details say why.",
    ("K-12", "pass"): "Every kernel module that the PC's security chip (TPM) recorded is one that TGOS published.",
    ("K-12", "fail"): "A kernel module was loaded that TGOS didn't publish for this version, or that it has withdrawn since. It can be a driver that was "
                      "built on this PC. The details name it.",
    ("K-12", "warn"): "Every recorded kernel module is one that TGOS published. A module that was loaded without a file leaves no record.",
    ("K-12", "unknown"): "TGOS couldn't compare the loaded kernel modules with its own list.",
    ("K-13", "pass"): "The PC's security chip (TPM) recorded that the kernel's protections were on when the system started.",
    ("K-13", "fail"): "The record from the start of the PC shows a kernel protection that wasn't on. The details name it.",
    ("K-13", "unknown"): "TGOS couldn't read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1).",
    ("K-14", "pass"): "When this PC started, the system's settings and services were the ones that TGOS came with.",
    ("K-14", "warn"): "When this PC started, some of the system's settings or services weren't the ones that TGOS came with. That's normal after you "
                      "install a driver, a launcher or a game's anti-cheat. The details name the changes.",
    ("K-14", "unknown"): "TGOS couldn't tell whether the system's settings were changed. The details say why.",
    ("K-15", "pass"): "The kernel, the innermost part of the system, has every published security fix that TGOS's list knows.",
    ("K-15", "warn"): "This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws "
                      "they fix.",
    ("K-15", "unknown"): "TGOS can't say whether this kernel has every published security fix. The details say why.",
    ("SB-5", "pass"): "The boot loader (GRUB) has every security fix that TGOS's list knows.",
    ("SB-5", "warn"): "The boot loader (GRUB) is missing published security fixes. This is a real gap: someone who already controls this PC, or can get at "
                      "its disk, could use it to start tampered software without these checks noticing.",
    ("SB-5", "unknown"): "TGOS couldn't read its whole list of boot loader fixes.",
}
UNPROVEN = ("TGOS records this at every protected start. This version of TGOS doesn't judge the record on any PC, so this check says nothing about your PC, "
            "good or bad.")
UNLISTED = ("The PC's security chip (TPM) recorded which system files were started. A remote check judges that record: a PC can't be the judge of its own files.")
LIST_DAMAGED = "TGOS couldn't compare the system files that were started, because a list of published TGOS versions is damaged. The details name it."
LIST_TO_DO = "What to do: install TGOS updates when they come out."
SERVICE_LIST_DAMAGED = ("The service that checked this PC couldn't compare the system files that were started, because its list of published TGOS versions is damaged. "
                        "The details name it.")
SERVICE_LIST_TO_DO = "Whoever runs the service has to replace the list. There's nothing to do on this PC."
FIXES_COMING = ("Newer security fixes for the kernel (the core of the system) came out{day}. You'll get them with a TGOS update.")
NONE_MISSING = ("This kernel (the core of the system) had every published security fix when TGOS last looked{day}. The next TGOS update looks again.")
SEAL_COMING = "TGOS seals its files against changes after an installation. It does that by itself in the first minutes, and your next restart uses the seal."
UNSEALED = ("This start didn't use the seal on the system's files, so a changed file wouldn't be noticed when it's read.")
UNSEALED_TO_DO = ("TGOS seals them by itself, beginning a few minutes after a start, and a later restart uses the seal. If this note is still here "
                  "after two more restarts, the details and this command say why: journalctl -b -u tgos-pin-config -u tgos-verity-migrate")
TO_DO = {
    ("K-15", "warn"): "What to do: install TGOS updates when they come out.",
    ("K-15", "unknown"): "What to do: install TGOS updates when they come out.",
    ("SB-5", "warn"): "What to do: install TGOS updates when they come out. If this note is still here after an update, the details say what to check next.",
    ("K-11", "unknown"): "What to do: look at the failed checks first.",
    ("K-14", "warn"): "What to do: if you recognize these changes, nothing. If you don't, ask someone you trust to take a look.",
    ("K-12", "fail"): "What to do: install TGOS updates. If you added a driver yourself, that's the likely reason.",
}


# The kernel parameters of Protected Gaming Mode that no counted check asks for, by what they do (KI-552). Any other one that is missing is named as it is.
SETTINGS = {
    "efi=disable_early_pci_dma": "the memory protection in the first moments of a start",
    "proc_mem.force_override=ptrace": "the lock on the memory of running programs",
    "module_blacklist=ryzen_smu": "the block on a driver that can change the processor's settings",
    "ima_policy=critical_data": "the full record of loaded drivers",
}


def settings(words: list[str], taken_back: dict[str, list[str]] | None = None) -> str:
    """Protection settings that a start lacks, for a person: what each does, the word itself, and which words take it back."""
    back = {w: f" ({', '.join(later)} {'takes' if len(later) == 1 else 'take'} it back)" for w, later in (taken_back or {}).items()}
    return "; ".join((f"{SETTINGS[w]} ({w})" if w in SETTINGS else w) + back.get(w, "") for w in words)


MONTHS = "January February March April May June July August September October November December".split()


def in_words(day: object) -> str:
    """"2027-01-22" as "January 22, 2027", in every language of the desktop; "" for anything else."""
    try:
        d = datetime.date.fromisoformat(day) if isinstance(day, str) else None
    except ValueError:
        d = None
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}" if d else ""


def old_loader(row) -> tuple[str, str]:
    """What SB-5 says besides its own words when TGOS's list names a day from which K-1 refuses this boot loader (D-332), and what to do then.
    The repair is out by that day (a list that names one before is an error, refusal.py), so the version that knows the day brings a newer boot loader itself: the
    restarts come first. Two, because the first start of an update puts the new boot loader in place and the next one uses it (D-230)."""
    refusal = row.evidence.get("refusal")
    day = in_words(refusal.get("from")) if isinstance(refusal, dict) else ""
    if not day:
        return f"{NO_EFFECT}.", TO_DO["SB-5", "warn"]
    now = row.evidence.get("refused_now") is True
    return (f"Since {day}, a PC that starts with it doesn't meet the security requirements (K-1)." if now else
            f"As of {day}, a PC that starts with it won't meet the security requirements (K-1).",
            "What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the details say what to check next.")


def explain(row) -> Plain | None:
    """The plain words for one row, None for a check that has none."""
    if row.id not in TITLES or row.eac_v2:
        return None
    title = f"{TITLES[row.id]} ({row.id})"
    if row.status == "n/a":
        return Plain(title, "It doesn't apply to this start of the PC. " + NOTHING_TO_DO, "n/a", "N/A")
    if row.status in ("fail", "unknown") and row.id in ("K-11", "K-13", "K-14") and row.evidence.get("only_unproven") is True:
        return Plain(title, f"{UNPROVEN} {NO_EFFECT}. {NOTHING_TO_DO}", "n/a", NOT_PROVEN)
    if row.status == "fail" and row.id == "K-11" and row.evidence.get("only_unsealed") is True:
        if row.evidence.get("seal_coming") is True:
            return Plain(title, f"{SEAL_COMING} {NO_EFFECT}.", "n/a", WITH_RESTART)
        return Plain(title, f"{UNSEALED} {NO_EFFECT}. {UNSEALED_TO_DO}", "warn", "NOTE")
    if row.status == "unknown" and row.id == "K-11" and row.evidence.get("list_unreadable") is True:
        said, to_do = (SERVICE_LIST_DAMAGED, SERVICE_LIST_TO_DO) if row.provenance == "verifier" else (LIST_DAMAGED, LIST_TO_DO)
        return Plain(title, f"{said} {NO_EFFECT}. {to_do}", row.status, row.status_label)
    if row.status == "unknown" and row.id == "K-11" and row.evidence.get("only_unlisted") is True:
        return Plain(title, f"{UNLISTED} {NO_EFFECT}. {NOTHING_TO_DO}", "n/a", NOT_JUDGED)
    lacks = row.evidence.get("lacks_fixes") if row.id == "K-15" else None
    first = in_words(lacks[0].get("published")) if isinstance(lacks, list) and lacks and isinstance(lacks[0], dict) else ""
    if row.id == "K-15" and row.evidence.get("overdue") is False and (row.status == "warn" or (row.status == "unknown" and row.evidence.get("fix_count") == 0)):
        # "unknown" with a missing repair is a warning that the engine took back, because the record of the start proves nothing: that stays a "?"
        words, day, word = (FIXES_COMING, first, WITH_UPDATE) if row.status == "warn" else (NONE_MISSING, in_words(row.evidence.get("list_read")), NONE_KNOWN)
        return Plain(title, f"{words.format(day=f' on {day}' * bool(day))} {NO_EFFECT}.", "n/a", word)
    text = TEXTS.get((row.id, row.status))
    if text is None:
        return None
    if row.status == "pass":
        return Plain(title, text, "pass", row.status_label)
    if (row.id, row.status) == ("K-15", "warn"):
        text += f" The first of these fixes came out on {first}." * bool(first)
    effect, todo = old_loader(row) if (row.id, row.status) == ("SB-5", "warn") else (f"{NO_EFFECT}.", TO_DO.get((row.id, row.status), NOTHING_TO_DO))
    return Plain(title, f"{text} {effect} {todo}", row.status, "NOTE" if row.status == "warn" else row.status_label)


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


REMOTE_NEEDS_IT = ("This check itself doesn't count. But a remote check by this TGOS version looks for two protections in this record (K-5 and IO-1), and says "
                   "\"not met\" when it doesn't find them there. What to do: restart the PC in Protected Gaming Mode, because TGOS makes the record during that "
                   "start, and have the PC checked again. If this stays, the details say why.")
NOTES_TITLE = "Good to know"
NOTES_TEXT = "These checks are shown for information. None of them changes the result at the top of this page."

NO_VERIFIER = "No remote check is set up. That's normal."
NO_VERIFIER_TEXT = ("In a remote check, a server judges proof from this PC's security chip (TPM). "
                    "What TGOS measured on this PC itself is on the page Overview.")
OLD_RESULT = ("A result of an earlier remote check is still saved on this PC. TGOS can't tell who made it, so it doesn't use it, whatever it says.")
