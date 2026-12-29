"""The dashboard's Updates page: what updates do on this PC, and the way back from a version that causes trouble. GTK-free (unit-tested).

Everything comes from one program of the image, /usr/libexec/tgos/tgos-failed-updates (E-310, D-155):

* `tgos-failed-updates status --json` runs as the desktop user, only reads, and says what `ujust tgos-updates status` says, plus
  what `back` would do. Nothing is worked out here.
* `pkexec tgos-failed-updates back-now DIGEST ENTRY [ENTRY]` (polkit action org.tgos.updates.back, an administrator's password) is
  what `ujust tgos-updates back` runs after its question. The program plans again as root and does nothing if the two versions, or the
  loaded copy that goes (the last word), are not the ones of the question. ENTRY is ostree's name CHECKSUM.SERIAL, "checksum" below.
* `systemctl reboot`, as the desktop user: logind says whether that user may.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..evidence import strict_json_loads
from .actions import PKEXEC, CommandResult, Outcome, _pkexec_denied, _spawn_failed, _tail

PROGRAM = "/usr/libexec/tgos/tgos-failed-updates"
STATUS_COMMAND = [PROGRAM, "status", "--json"]
RESTART_COMMAND = ["/usr/bin/systemctl", "reboot"]
STATUS_FORMAT = "tgos-updates-status/1"          # tgos-failed-updates, STATUS_FORMAT
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
CHECKSUM = re.compile(r"[0-9a-f]{64}(\.[0-9]{1,6})?")           # ostree's name of an entry of the boot menu: the commit and its serial
RELEASE = re.compile(r"TGOS (\d+\.\d+\.\d+)")
PROJECT = "https://github.com/mattgrass2001-bit/tgos"
HELP_URL = f"{PROJECT}/blob/main/docs/when-something-goes-wrong.md"
MAX_TEXT = 1000
LEFT = "left with `ujust tgos-updates back`"     # the terminal's words for a version that a person left, there or on this page

NOT_STARTING = ("Restart the PC. At every start the boot menu shows for five seconds: press an arrow key to make it wait. "
                "Choose the line that ends in \"(ostree:1)\", the version before, and press Enter. If that one has the same trouble, "
                "do it again with \"(ostree:2)\", if the menu has it. Once one has started, open this page again: it tells you what to keep.")
KEPT = ("Your files, games and saves in your home folder stay. System settings that changed since the update are the way they were in {keep}: if you changed your "
        "password since then, the old one is back, and Wi-Fi networks saved for all users since then are gone.")
UNTIL_THEN = "Until then this PC doesn't have the fixes in {leave}."
# An update loaded before that restart starts instead. tgos-keep-version then keeps the version to go back to, if there is room (KI-180, D-157).
SOON = "If an update loads a newer version before you restart, that one starts instead. {keep} stays on this PC too, as long as there's room for it."
BUSY = "Nothing was changed: the dashboard is still busy with something else. Try again in a moment."
ON_HOLD = "nothing newer: "                      # tgos-failed-updates, follows(): how the words for a held version or build begin
HELD = re.compile(re.escape(ON_HOLD) + r"held on (.+) \(`(ujust tgos-updates(?: dev)?)` ends that\)(.*)")
TAKE = re.compile(r"sudo (?:bootc|rpm-ostree) upgrade(?: --allow-downgrade)?")


@dataclass
class UpdatesView:
    """What the page shows. `state`: loading | ok | unavailable (then `message` says why)."""
    state: str = "loading"
    message: str = "Reading what updates do on this PC..."
    running: str = ""
    follows: str = ""
    daily: str = ""
    updating: bool = False
    updating_text: str = ""          # that an update runs right now
    ready: str = ""                  # an update that is loaded for the next start
    check: str = ""                  # this start did not pass greenboot's check, and what to do (E-760)
    trouble: str = ""                # the last update didn't work, why, and what to do (D-387)
    not_written: str = ""            # the version loaded at the last shutdown did not get into the boot menu, why, and what to do (KI-250)
    lost: str = ""                   # what was changed with rpm-ostree and is not in the version that runs (KI-416)
    next_start: str = ""             # another version that starts next (chosen by `back`, or the running one came from the boot menu)
    restart: str = ""                # what a restart changes, if the page offers one: not away from the version to keep, nor during an update
    skipped: list[str] = field(default_factory=list)
    skipped_note: str = ""           # why the list cannot be shown
    skipped_do: str = ""             # how to take the newest version although updates skip it
    back: str = "none"               # possible | done | none (then back_text says why)
    back_text: str = ""
    keep: str = ""
    leave: str = ""
    back_accounts: str = ""          # accounts that the older version does not have, in words
    back_held: str = ""              # who in the older version could open those accounts' files, in words
    back_again: str = ""             # accounts that were deleted since and that the older version still has, in words
    back_missing: str = ""           # extra packages and other rpm-ostree changes that the older version does not have, in words
    back_drop: bool = False          # a loaded copy of the version to leave (a kernel parameter added by hand, for example) goes
    back_restart: bool = False       # the older version starts only after a restart (the newer one runs now)
    digest: str = ""
    checksum: str = ""
    drop_checksum: str = ""          # of the loaded copy that goes, "" when there is none
    release_url: str = ""

    def news(self) -> list[str]:
        """What is loaded, what starts next, and what did not arrive (KI-250), for the top of the page: never "nothing is waiting" beside one of them."""
        said = [t for t in (self.check, self.not_written, self.lost, self.trouble, self.ready, self.next_start) if t]
        return said if said or self.updating_text or self.restart else ["No newer version is waiting for a restart."]


def _text(value) -> str:
    """One line of printable text, or "" (the program's own words; versions in them come from an image's metadata)."""
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in " ".join(value.split()) if ch.isprintable())[:MAX_TEXT]


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:] if text else ""


def unavailable(why: str) -> UpdatesView:
    return UpdatesView(state="unavailable", message=why)


def view(res: CommandResult) -> UpdatesView:
    """The page from what `tgos-failed-updates status --json` printed. Anything that is not its own format is not shown."""
    if res.spawn_error:
        return unavailable("This system has no TGOS program that tells what updates do, or it couldn't be started "
                           f"({_text(res.spawn_error)}).")
    try:
        doc = strict_json_loads(res.stdout or "")
    except ValueError:
        doc = None
    if not isinstance(doc, dict) or doc.get("format") != STATUS_FORMAT:
        return unavailable("TGOS couldn't read what updates do. In Terminal, `ujust tgos-updates status` says more."
                           + (f" ({_text(_tail(res.stderr, 2))})" if (res.stderr or "").strip() else ""))
    if doc.get("error"):
        return unavailable(_text(doc["error"]) or "TGOS couldn't read what updates do.")
    v = UpdatesView(state="ok", message="", running=_text(doc.get("running")) or "an unknown version", follows=_follows(_text(doc.get("follows"))),
                    daily=_text(doc.get("daily")), trouble=_text(doc.get("trouble")), updating=doc.get("updating") is True)
    v.updating_text = "An update is running right now. This page refreshes by itself." if v.updating else ""     # not known: `back` says so
    release = RELEASE.fullmatch(v.running)
    v.release_url = f"{PROJECT}/releases/tag/v{release.group(1)}" if release else ""
    loaded, nxt = doc.get("loaded"), doc.get("next")
    if isinstance(loaded, dict):
        what = "" if loaded.get("same") is True else _text(loaded.get("version")) or "a new version"
        v.ready = f"{_sentence(what) or 'A change of this version'} is loaded. It starts after the next normal restart or shutdown."
        v.restart = f"After the restart, this PC runs {what}." if what else "After the restart, this PC runs this version again, with the change that's loaded."
    elif isinstance(nxt, dict):
        what = "" if nxt.get("same") is True else _text(nxt.get("version")) or "another version"
        v.next_start = (f"The next start runs {what}, not the version that runs now." if what else
                        "The next start runs this version with other packages, another address or other kernel parameters.")
        v.restart = f"After the restart, this PC runs {what}." if what else "After the restart, this PC runs this version again, but with other packages, another address or other kernel parameters."
    v.not_written, v.check, v.lost = _text(doc.get("not_written")), _text(doc.get("check")), _text(doc.get("lost"))
    skipped = doc.get("skipped")
    v.skipped = [t for t in (_sentence(_text(e)).replace(LEFT, "left") for e in skipped) if t] if isinstance(skipped, list) else []
    v.skipped_note = {"read": "", "damaged": "The list of skipped versions is damaged; while it is, updates skip nothing."}.get(
        doc.get("skipped_list"), "Only an administrator can read the list of skipped versions on this PC: "
                                 f"`sudo {PROGRAM} status` in Terminal shows it.")
    if v.skipped and TAKE.fullmatch(take := _text(doc.get("take"))):
        v.skipped_do = f"Want the newest version anyway? Run `{take}` in Terminal, then restart the PC."
    _back(v, doc.get("back"))
    if v.updating or (v.keep and not v.back_restart):       # the running version is the one to keep: no button that leaves it
        v.restart = ""
    return v


def _follows(text: str) -> str:
    if held := HELD.fullmatch(text):
        return f"This PC is on hold: it stays on {held[1]}{held[3]}. To get updates again, run `{held[2]}` in Terminal."
    return f"Updates follow: {text}." if text else ""


def _back(v: UpdatesView, back) -> None:
    back = back if isinstance(back, dict) else {}
    keep, leave = _text(back.get("keep")), _text(back.get("leave"))
    digest, checksum, drop = back.get("digest"), back.get("checksum"), str(back.get("drop_checksum", ""))
    if back.get("possible") is not True:
        v.back_text = _text(back.get("why")) or "Going back isn't possible from this page right now. In Terminal, `ujust tgos-updates back` says more."
        return
    if not (keep and leave and isinstance(digest, str) and DIGEST.fullmatch(digest) and isinstance(checksum, str)
            and CHECKSUM.fullmatch(checksum) and (not drop or CHECKSUM.fullmatch(drop))):
        v.back_text = "TGOS couldn't read which version this PC would go back to."
        return
    v.keep, v.leave, v.digest, v.checksum, v.drop_checksum = keep, leave, digest, checksum, drop
    v.back_restart, v.back_drop, v.back_missing = back.get("restart") is True, back.get("drop") is True, _text(back.get("missing"))
    v.back_accounts, v.back_again, v.back_held = _text(back.get("accounts")), _text(back.get("again")), _text(back.get("held"))
    if back.get("done") is True:
        v.back = "done"
        v.back_text = (f"Done already: {keep} starts next, and updates skip {leave}. You'll get the next new version as usual."
                       + (f" {SOON.format(keep=keep)} If {keep} doesn't start, this PC comes back to {leave} by itself after four tries." if v.back_restart else f" If {keep} has the same trouble, the help page says how to load a still older version."))
        return
    if back.get("failed") is True and not v.back_restart:
        v.back = "done"
        v.back_text = (f"There's nothing to do: {leave} didn't start properly here, so this PC runs {keep} and updates skip {leave}. You'll get "
                       "the next new version as usual.")
        return
    v.back = "possible"
    v.back_text = ((f"This PC can go back to TGOS {keep}, the older version that's still on it." if v.back_restart else
                    f"This PC runs TGOS {keep} now, and the newer {leave} is on it too. You can keep {keep}.")
                   + f" Updates then skip {leave}, and you'll get the next new version as usual."
                   + (f" {_text(back.get('instead'))}" if back.get("instead") else ""))


def question(v: UpdatesView) -> tuple[str, str, str]:
    """(heading, text, button) of the question before going back: what `ujust tgos-updates back` says before it asks."""
    first = (f"From the next restart on, this PC runs TGOS {v.keep}, and updates skip {v.leave}." if v.back_restart else
             f"TGOS {v.keep} is running now, and this PC keeps starting with it. Updates skip {v.leave}. No restart is needed.")
    first += f" The change to {v.leave} that's waiting for the next start will be dropped." if v.back_drop else ""
    first += (f" TGOS {v.keep} doesn't have what you changed with rpm-ostree since: {v.back_missing}. If you still need any of it, make "
              f"the change again in TGOS {v.keep}.") if v.back_missing else ""
    first += (f" TGOS {v.keep} doesn't have these accounts, because they were made since: {v.back_accounts}. Their files stay. After the restart, make them again before anybody makes another "
              "account: a new one could open their files." + (f" In TGOS {v.keep}, {v.back_held} can open some of them until then, because the numbers are the same." if v.back_held else "")
              + " The help page says how.") if v.back_accounts else ""
    first += (f" These accounts aren't in TGOS {v.leave} anymore, but {v.keep} still has them, with their old passwords: {v.back_again}. If you don't want one, delete it there too.") if v.back_again else ""
    heading = f"Go back to TGOS {v.keep}?" if v.back_restart else f"Keep TGOS {v.keep}?"
    return heading, f"{first} You'll get the next new version as usual. {UNTIL_THEN.format(leave=v.leave)}\n\n{KEPT.format(keep=v.keep)}", \
        "Go back" if v.back_restart else "Keep it"


def back_command(v: UpdatesView) -> list[str]:
    checksums = [v.checksum, *filter(None, [v.drop_checksum])]
    if v.back != "possible" or not DIGEST.fullmatch(v.digest) or not all(CHECKSUM.fullmatch(c) for c in checksums):
        raise ValueError("there's no version to go back to")
    return [PKEXEC, PROGRAM, "back-now", v.digest, *checksums]


def interpret_back(v: UpdatesView, res: CommandResult) -> Outcome:
    for check in (_spawn_failed(res), _pkexec_denied(res)):
        if check:
            return check
    if res.returncode == 0:
        return Outcome(True, f"From the next restart on, this PC runs TGOS {v.keep}. Updates skip {v.leave}." if v.back_restart else
                       f"TGOS {v.keep} stays. Updates skip {v.leave}. No restart is needed.")
    return Outcome(False, _text(res.stdout) or f"Going back failed (exit {res.returncode}): {_text(_tail(res.stderr)) or 'no message'}")


def interpret_restart(res: CommandResult) -> Outcome:
    if not res.spawn_error and res.returncode == 0:
        return Outcome(True, "Restarting now...")
    return Outcome(False, "The PC didn't restart. Another program may be blocking it right now, for example because it's installing new "
                          "firmware (`systemd-inhibit --list` shows which one). Don't switch the PC off. Wait until that's done, then try again, or restart from the start menu."
                          + (f" [{_text(res.spawn_error or _tail(res.stderr))}]" if (res.spawn_error or res.stderr or "").strip() else ""))
